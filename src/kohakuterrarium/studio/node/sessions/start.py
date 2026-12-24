"""Start sessions on the engine of a node."""

import asyncio
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.serde import unpack_agent_config
from kohakuterrarium.llm.profiles.resolve import choose_login_of
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import open_owned_store
from kohakuterrarium.studio.node.sessions.handles import session_handle
from kohakuterrarium.studio.node.sessions.stopping import stop_session
from kohakuterrarium.studio.sessions import index_hooks as _index_hooks
from kohakuterrarium.studio.sessions import live as _live
from kohakuterrarium.studio.sessions import summary as _summary
from kohakuterrarium.studio.sessions.handles import Session, now_iso
from kohakuterrarium.studio.sessions.live.starting import clear_start, unfinished_start
from kohakuterrarium.studio.sessions.module_defaults import (
    initialize_modules,
    session_defaults,
)
from kohakuterrarium.studio.sessions.naming import persist_session_name
from kohakuterrarium.studio.sessions.registry import meta_for, stores_for
from kohakuterrarium.studio.sessions.store_attach import (
    attach_session_store_for_creature,
    session_dir,
)
from kohakuterrarium.terrarium.config import TerrariumConfig, load_terrarium_config
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.session.autosession import (
    announce_opening,
    end_failed_session,
)
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.mobile_sandbox import default_workdir

logger = get_logger(__name__)


def normalize_pwd(pwd: str | None) -> str | None:
    if pwd is None:
        return None
    resolved = str(Path(pwd).expanduser().resolve())
    p = Path(resolved)
    if not p.exists():
        raise ValueError(f"Working directory does not exist: {pwd}")
    if not p.is_dir():
        raise ValueError(f"Working directory is not a directory: {pwd}")
    return resolved


async def start_creature(
    service: Any,
    *,
    config_path: str | None = None,
    config: Any = None,
    llm: str | None = None,
    pwd: str | None = None,
    name: str | None = None,
    watched: bool = False,
    comes_back: bool = True,
) -> Session:
    """Start a session of one creature; a failed start leaves nothing behind.

    ``comes_back`` as in :func:`~kohakuterrarium.studio.sessions.live.starting.starting`.
    """
    _live.track(service.engine)
    with _live.starting(watched=watched, comes_back=comes_back):
        return await _start_creature(
            service,
            config_path=config_path,
            config=config,
            llm=llm,
            pwd=pwd,
            name=name,
            watched=watched,
        )


async def _start_creature(
    service: Any,
    *,
    config_path: str | None,
    config: Any,
    llm: str | None,
    pwd: str | None,
    name: str | None,
    watched: bool,
) -> Session:
    source = config_path or config
    if source is None:
        raise ValueError("Must provide config_path or config")
    defaults = session_defaults(watched)
    pwd = normalize_pwd(pwd)
    engine = service.engine
    if engine.host_resources:
        choose_login_of(llm)
    # The engine must receive the display name before autosession attaches;
    # persisted event keys are derived from the configured name at attach time.
    creature = await engine.add_creature(
        source,
        llm=llm,
        pwd=pwd,
        is_privileged=True,
        strict=False,
        name=name,
        io="hosted",
        start=False,
    )
    cid = creature.creature_id
    try:
        await attach_session_store_for_creature(
            engine, creature, config_path=config_path or ""
        )
        if name and name.strip():
            persist_session_name(service, creature.graph_id, creature.name)
        await initialize_modules(service, cid, defaults)
        await engine.start(cid)
    except BaseException:
        await _undo_start(service, engine, [creature])
        raise
    sid = creature.graph_id
    meta_for(service)[sid] = {
        "name": creature.name,
        "config_path": config_path or "",
        "pwd": pwd or str(default_workdir()),
        "created_at": now_iso(),
    }
    _summary.track(engine)
    logger.info("Creature session started", session_id=sid, creature_id=cid)
    return session_handle(engine, sid)


async def start_terrarium(
    service: Any,
    *,
    config_path: str | None = None,
    config: TerrariumConfig | None = None,
    pwd: str | None = None,
    name: str | None = None,
    llm: str | None = None,
    watched: bool = False,
) -> Session:
    """Apply a recipe into a fresh graph and start every creature."""
    _live.track(service.engine)
    with _live.starting(watched=watched):
        return await _start_terrarium(
            service,
            config_path=config_path,
            config=config,
            pwd=pwd,
            name=name.strip() if name else "",
            llm=llm,
            watched=watched,
        )


async def _start_terrarium(
    service: Any,
    *,
    config_path: str | None,
    config: TerrariumConfig | None,
    pwd: str | None,
    name: str,
    llm: str | None,
    watched: bool,
) -> Session:
    defaults = session_defaults(watched)
    engine = service.engine
    if engine.host_resources:
        choose_login_of(llm)
    pwd = normalize_pwd(pwd)
    if config_path:
        # The config loader resolves package references.
        cfg = load_terrarium_config(config_path)
    elif config is not None:
        cfg = config
    else:
        raise ValueError("Must provide config_path or config")

    # Studio owns the richer recipe metadata store. Disabling autosession avoids
    # two live handles for the same path, which would prevent deletion on Windows.
    graph = await engine.apply_recipe(
        cfg,
        pwd=pwd,
        llm=llm,
        strict=False,
        session=False,
        start=False,
        io="hosted",
    )
    sid = graph.graph_id
    # In the order the recipe added them: a root starts last.
    members = [
        c for c in engine.list_creatures() if c.creature_id in graph.creature_ids
    ]
    created: str | None = None

    # Recipe sessions persist Studio-specific topology metadata.
    try:
        sess_dir = session_dir()
        path = Path(sess_dir) / f"{sid}.kohakutr"
        if is_new := not path.exists():
            announce_opening(engine, sid, path)
        store = await _recipe_store(
            path, cfg, config_path=config_path, pwd=pwd, name=name
        )
        try:
            await engine.attach_session(sid, store)
        except BaseException:
            store.close(update_status=False)
            raise
        engine._owned_sessions.add(sid)
        created = str(store.path) if is_new else None
        stores_for(service)[sid] = store
        _index_hooks.attach(sid, store, sess_dir)
        for cid in graph.creature_ids:
            await initialize_modules(service, cid, defaults)
    except Exception as exc:
        if defaults:
            await _undo_start(service, engine, members, created)
            raise
        logger.warning("Session store creation failed", error=str(exc))
    except BaseException:
        await _undo_start(service, engine, members, created)
        raise
    try:
        for creature in members:
            await engine.start(creature)
    except BaseException:
        await _undo_start(service, engine, members, created)
        raise

    meta_for(service)[sid] = {
        "name": name or cfg.name,
        "config_path": config_path or "",
        "pwd": pwd or str(default_workdir()),
        "created_at": now_iso(),
        "has_root": cfg.root is not None,
    }
    _summary.track(engine)
    logger.info("Terrarium session started", session_id=sid)
    return session_handle(engine, sid)


async def _recipe_store(
    path: Path,
    cfg: TerrariumConfig,
    *,
    config_path: str | None,
    pwd: str | None,
    name: str,
) -> SessionStore:
    """Create the session file of a recipe, with what the recipe says about itself."""
    path.parent.mkdir(parents=True, exist_ok=True)
    return await open_owned_store(
        _open_recipe_store,
        path,
        name,
        session_id=path.stem,
        config_type="terrarium",
        config_path=config_path or "",
        pwd=pwd or str(default_workdir()),
        agents=[c.name for c in cfg.creatures] + (["root"] if cfg.root else []),
        terrarium_name=cfg.name,
        terrarium_channels=[
            {
                "name": ch.name,
                "type": ch.channel_type,
                "description": ch.description,
            }
            for ch in cfg.channels
        ],
        terrarium_creatures=[
            {
                "name": c.name,
                "listen": c.listen_channels,
                "send": c.send_channels,
            }
            for c in cfg.creatures
        ],
    )


def _open_recipe_store(path: Path, name: str, **meta: Any) -> SessionStore:
    """Open a recipe's session file, write its metadata and its ``name`` (blocking)."""
    store = SessionStore(path, writer_lock=True)
    try:
        store.init_meta(**meta)
        if name:
            store.meta["name"] = name
    except BaseException:
        store.close(update_status=False)
        raise
    return store


async def _undo_start(
    service: Any,
    engine: Terrarium,
    creatures: list[Creature],
    created: str | None = None,
) -> None:
    """Remove what a failed session start added; other history stays.

    ``created`` is the session file the start made for all of ``creatures``.
    """
    for creature in creatures:
        if creature.creature_id in engine:
            await engine.remove_creature(creature, split=False)
    files = {c.created_session for c in creatures} | {created}
    names = [record_key(creature) for creature in creatures]
    for sid in {creature.graph_id for creature in creatures}:
        if sid in engine._topology.graphs:
            continue
        stores_for(service).pop(sid, None)
        hook = _index_hooks.registry().pop(sid, None)
        if hook is not None:
            await asyncio.to_thread(hook.detach)
        await end_failed_session(engine, sid, files - {None}, names)


async def finish_start(service: Any, session_id: str) -> None:
    """Set up the creatures of a session that was just opened, if its start was cut off.

    One that cannot be set up is stopped again.
    """
    engine = service.engine
    store = engine._session_stores.get(session_id)
    start = unfinished_start(store) if store is not None else None
    if start is None:
        return
    try:
        defaults = session_defaults(bool(start.get("watched")))
        for cid in list(engine.get_graph(session_id).creature_ids):
            await initialize_modules(service, cid, defaults)
        await asyncio.to_thread(clear_start, store)
    except BaseException:
        await stop_session(service, session_id=session_id)
        raise


@node_op("sessions.start_creature")
async def start_creature_op(
    service: Any, *, config: Any = None, **request: Any
) -> dict[str, Any]:
    """:func:`start_creature`; ``config`` may be a packed agent config."""
    if isinstance(config, dict):
        config = unpack_agent_config(config)
    return (await start_creature(service, config=config, **request)).to_dict()


@node_op("sessions.start_terrarium")
async def start_terrarium_op(
    service: Any, *, apart: Sequence[str] = (), **request: Any
) -> dict[str, Any]:
    """:func:`start_terrarium`; no creature gets an id of ``apart``."""
    with service.engine._recipe_identities.apart_from(apart):
        return (await start_terrarium(service, **request)).to_dict()
