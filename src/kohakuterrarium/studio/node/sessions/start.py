"""Start sessions on the engine of a node."""

import asyncio
from collections.abc import Sequence
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.serde import unpack_agent_config
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.core.trigger_manager import CLOCK_RESTS
from kohakuterrarium.hypha.saved import placed_as
from kohakuterrarium.llm.profiles.resolve import choose_login_of
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import open_owned_store
from kohakuterrarium.studio.node.sessions.handles import session_handle
from kohakuterrarium.studio.persistence.kept_keys import drop_unused, keys_of
from kohakuterrarium.studio.sessions import index_hooks as _index_hooks
from kohakuterrarium.studio.sessions import live as _live
from kohakuterrarium.studio.sessions import summary as _summary
from kohakuterrarium.studio.sessions.handles import Session, now_iso
from kohakuterrarium.studio.sessions.module_defaults import session_defaults
from kohakuterrarium.studio.sessions.naming import persist_session_name
from kohakuterrarium.studio.sessions.registry import meta_for, stores_for
from kohakuterrarium.studio.sessions.store_attach import (
    attach_session_store_for_creature,
)
from kohakuterrarium.terrarium.config import TerrariumConfig, load_terrarium_config
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.recipe.again import said_by_recipe
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.session.autosession import (
    announce_opening,
    default_session_dir,
    end_failed_session,
    open_drives,
)
from kohakuterrarium.terrarium.session.joined_name import write_name
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.mobile_sandbox import default_workdir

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


def _folder_of(members: list[Any], pwd: str | None) -> str:
    """The folder a session is listed under: that of members at another place stands
    here for the one there."""
    away = [one for one in members if hands_of(one.agent) is not None]
    if away and len(away) == len(members):
        return away[0].agent.workspace.get()
    return pwd or str(default_workdir())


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
    clock_rests: bool = False,
    works_at: str | None = None,
    package_tools_here: bool | None = None,
) -> Session:
    """Start a session of one creature; a failed start leaves nothing behind.

    ``comes_back`` as in :func:`~kohakuterrarium.studio.sessions.live.starting.as_start`.
    With ``clock_rests`` its timers and schedules wake nobody in this session.
    ``works_at`` is another place for its tools, ``package_tools_here`` the word for
    those of packages.
    """
    _live.track(service.engine)
    _index_hooks.follow(service.engine)
    return await _live.as_start(
        service.engine,
        _start_creature(
            service,
            config_path=config_path,
            config=config,
            llm=llm,
            pwd=pwd,
            name=name,
            watched=watched,
            clock_rests=clock_rests,
            placed=placed_as(works_at, package_tools_here),
        ),
        partial(_take_back, service),
        comes_back=comes_back,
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
    clock_rests: bool,
    placed: dict[str, Any],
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
        settings={"defaults": defaults},
        **placed,
    )
    cid = creature.creature_id
    try:
        await attach_session_store_for_creature(
            engine, creature, config_path=config_path or ""
        )
        if name and name.strip():
            persist_session_name(
                service, creature.graph_id, creature.name, chosen=False
            )
        if clock_rests:
            store = engine._session_stores[creature.graph_id]
            await store.run(store.meta.__setitem__, CLOCK_RESTS, True)
        await engine.settle(cid)
        await engine.start(cid)
    except BaseException:
        await _undo_start(service, engine, [creature])
        raise
    sid = creature.graph_id
    meta_for(service)[sid] = {
        # The user may have renamed it meanwhile.
        "name": (meta_for(service).get(sid) or {}).get("name") or creature.name,
        "config_path": config_path or "",
        "pwd": _folder_of([creature], pwd),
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
    comes_back: bool = True,
    clock_rests: bool = False,
    works_at: str | None = None,
    package_tools_here: bool | None = None,
) -> Session:
    """Apply a recipe into a fresh graph and start every creature.

    ``comes_back`` and ``clock_rests`` as in :func:`start_creature`.
    """
    _live.track(service.engine)
    _index_hooks.follow(service.engine)
    return await _live.as_start(
        service.engine,
        _start_terrarium(
            service,
            config_path=config_path,
            config=config,
            pwd=pwd,
            name=name.strip() if name else "",
            llm=llm,
            watched=watched,
            clock_rests=clock_rests,
            placed=placed_as(works_at, package_tools_here),
        ),
        partial(_take_back, service),
        comes_back=comes_back,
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
    clock_rests: bool,
    placed: dict[str, Any],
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
        settings={"defaults": defaults},
        **placed,
    )
    sid = graph.graph_id
    # In the order the recipe added them: a root starts last.
    members = [
        c for c in engine.list_creatures() if c.creature_id in graph.creature_ids
    ]
    created: str | None = None

    # Recipe sessions persist Studio-specific topology metadata.
    try:
        path = default_session_dir(engine) / f"{sid}.kohakutr"
        if is_new := not path.exists():
            announce_opening(engine, sid, path)
        store = await _recipe_store(
            path, cfg, config_path=config_path, pwd=pwd, name=name
        )
        try:
            if is_new:
                await store.run(open_drives, engine, store)
            if clock_rests:
                await store.run(store.meta.__setitem__, CLOCK_RESTS, True)
            await engine.attach_session(sid, store)
        except BaseException:
            store.close(update_status=False)
            raise
        engine._owned_sessions.add(sid)
        created = str(store.path) if is_new else None
        stores_for(service)[sid] = store
        _index_hooks.attach(sid, store)
        for cid in graph.creature_ids:
            await engine.settle(cid)
    except Exception as exc:
        if defaults:
            await _undo_start(service, engine, members, created)
            raise
        logger.warning("Session store creation failed", error=str(exc))
    except BaseException:
        await _undo_start(service, engine, members, created)
        raise
    try:
        await engine.start_all(members)
    except BaseException:
        await _undo_start(service, engine, members, created)
        raise

    meta_for(service)[sid] = {
        "name": (meta_for(service).get(sid) or {}).get("name") or name or cfg.name,
        "config_path": config_path or "",
        "pwd": _folder_of(members, pwd),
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
        pwd=pwd or str(default_workdir()),
        agents=[c.name for c in cfg.creatures] + (["root"] if cfg.root else []),
        **said_by_recipe(cfg, config_path or ""),
    )


def _open_recipe_store(path: Path, name: str, **meta: Any) -> SessionStore:
    """Open a recipe's session file, write its metadata and its ``name`` (blocking)."""
    store = SessionStore(path, writer_lock=True)
    try:
        store.init_meta(**meta)
        if name:
            write_name(store.meta, name, chosen=False)
    except BaseException:
        store.close(update_status=False)
        raise
    return store


async def _take_back(service: Any, session: Session) -> None:
    """Remove a session that has just started and that nobody waits for."""
    engine, sid = service.engine, session.session_id
    store = engine._session_stores.get(sid)
    members = [one for one in engine.list_creatures() if one.graph_id == sid]
    await _undo_start(service, engine, members, store and str(store.path))
    meta_for(service).pop(sid, None)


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
    paths = [Path(file) for file in files - {None}]
    keys = await asyncio.to_thread(keys_of, *paths)
    for sid in {creature.graph_id for creature in creatures}:
        if sid in engine._topology.graphs:
            continue
        stores_for(service).pop(sid, None)
        hook = _index_hooks.registry().pop(sid, None)
        if hook is not None:
            await asyncio.to_thread(hook.detach)
        await end_failed_session(engine, sid, files - {None}, names)
    gone = [path for path in paths if not path.exists()]
    await asyncio.to_thread(drop_unused, keys, *gone)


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
