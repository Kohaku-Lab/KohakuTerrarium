"""Manage Studio sessions backed by Terrarium graphs.

A standalone creature starts in a new single-creature graph, while a terrarium
recipe populates one graph with all configured creatures. Per-creature behavior
is implemented by the sibling ``creature_*.py`` modules.
"""

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import open_owned_store
from kohakuterrarium.studio.sessions import remote_meta, remote_terrarium, stop as _stop
from kohakuterrarium.external.access import normalize_capabilities
from kohakuterrarium.studio.sessions.cluster import fold as cluster_fold
from kohakuterrarium.studio.sessions import index_hooks as _index_hooks
from kohakuterrarium.studio.sessions import live as _live
from kohakuterrarium.studio.sessions import summary as _summary
from kohakuterrarium.studio.sessions.module_defaults import (
    initialize_modules,
    session_defaults,
)
from kohakuterrarium.llm.profiles.resolve import choose_login_of
from kohakuterrarium.studio.setup.approvals import gate_defaults
from kohakuterrarium.studio.sessions.find import (
    find_creature,  # noqa: F401 — re-export for external callers
)
from kohakuterrarium.studio.sessions.handles import Session, SessionListing
from kohakuterrarium.studio.sessions.naming import (  # noqa: F401 — re-exports
    persist_session_name,
    rename_creature,
    show_creature_as,
)
from kohakuterrarium.studio.sessions.registry import (  # noqa: F401 — re-exports
    get_session_meta,
    get_session_store,
    list_session_stores,
    meta_for,
    register_session_meta,
    session_pwd,
    stores_for,
)
from kohakuterrarium.studio.sessions.store_attach import (
    attach_session_store_for_creature,  # noqa: F401 — re-export
    session_dir as _session_dir,
)
from kohakuterrarium.terrarium.config import (
    CreatureConfig,
    TerrariumConfig,
    load_terrarium_config,
)
from kohakuterrarium.studio._runtime import as_engine, host_engine_or_none
from kohakuterrarium.terrarium import TerrariumService
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.terrarium.session.autosession import end_failed_session
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.mobile_sandbox import default_workdir

logger = get_logger(__name__)


# Session metadata and stores are scoped to the runtime anchor so independent
# engines or services in one process cannot share bookkeeping.

# Preserve private aliases used by compatibility callers and tests.
_cluster_groups = cluster_fold.cluster_groups
_sid_to_primary = cluster_fold.sid_to_primary
_fold_session_listings = cluster_fold.fold_session_listings


def _fold_session_creatures(service, primary_sid, *, live_creatures=None):
    return cluster_fold.fold_session_creatures(
        service, primary_sid, meta_for(service), live_creatures=live_creatures
    )


def _normalize_pwd(pwd: str | None) -> str | None:
    if pwd is None:
        return None
    resolved = str(Path(pwd).expanduser().resolve())
    p = Path(resolved)
    if not p.exists():
        raise ValueError(f"Working directory does not exist: {pwd}")
    if not p.is_dir():
        raise ValueError(f"Working directory is not a directory: {pwd}")
    return resolved


def now_iso() -> str:
    """UTC ISO-8601 timestamp — the studio-tier ``created_at`` format."""
    return datetime.now(timezone.utc).isoformat()


# Preserve the private timestamp alias used by existing callers.
_now_iso = now_iso


async def start_creature(
    service: "TerrariumService",
    *,
    config_path: str | None = None,
    config=None,
    llm: str | None = None,
    pwd: str | None = None,
    name: str | None = None,
    on_node: str = "_host",
    watched: bool = False,
) -> Session:
    """Create and start a standalone creature.  Returns a Session handle.

    ``watched`` says that a person sees the session, who may be asked before
    it changes something.

    ``config_path`` may be a path or a ``@pkg/...`` reference; ``config``
    is an already-loaded :class:`AgentConfig`.  Exactly one is required.

    ``on_node`` (default ``"_host"``) selects the runtime node.  For a
    remote worker, package references resolve against that worker's
    installed packages. Filesystem paths must be worker-side absolute
    paths; host-local files can first be copied via
    ``POST /api/nodes/{node_id}/deploy/creature``.
    """
    defaults = session_defaults(watched)
    # Only host-targeted paths can be validated against the host filesystem;
    # remote workers validate their own paths during creature creation.
    if on_node == "_host":
        pwd = _normalize_pwd(pwd)
        # Lab hosts coordinate workers but do not run agents themselves.
        if hasattr(service, "connected_nodes"):
            raise ValueError(
                "lab-host mode runs no agents on the host — spawn on a "
                "worker node (pass on_node=<worker name>)"
            )
        # The engine must receive the display name before autosession attaches;
        # persisted event keys are derived from the configured name at attach time.
        engine = as_engine(service)
        if engine.host_resources:
            choose_login_of(llm)
        if config_path:
            creature = await engine.add_creature(
                config_path,
                llm=llm,
                pwd=pwd,
                is_privileged=True,
                strict=False,
                name=name,
                io="none",
                start=False,
            )
        elif config is not None:
            creature = await engine.add_creature(
                config,
                llm=llm,
                pwd=pwd,
                is_privileged=True,
                strict=False,
                name=name,
                io="none",
                start=False,
            )
        else:
            raise ValueError("Must provide config_path or config")
        cid = creature.creature_id
        try:
            await attach_session_store_for_creature(
                engine, creature, config_path=config_path or ""
            )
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
            "created_at": _now_iso(),
        }
        if name and name.strip():
            persist_session_name(service, sid, creature.name)
        _live.track(engine)
        _summary.track(engine)
        logger.info("Creature session started", session_id=sid, creature_id=cid)
        return _build_session_handle(engine, sid, meta_for(service))

    # Remote creation is service-routed; the worker attaches its session store
    # and the controller synthesizes a Session from the returned identity.
    spawn_payload: Any = config if config is not None else config_path
    if spawn_payload is None:
        raise ValueError("Must provide config_path or config")
    # Package references are resolved against the worker's installed packages.
    info = await service.add_creature(
        spawn_payload,
        is_privileged=True,
        pwd=pwd,
        llm=llm,
        on_node=on_node,
        name=name.strip() if name and name.strip() else None,
        start=not defaults,
    )
    sid = info.graph_id
    try:
        await initialize_modules(service, info.creature_id, defaults)
        if defaults:
            await service.start_creature(info.creature_id)
    except BaseException:
        await service.remove_creature(info.creature_id)
        raise
    remote_session_path = ""
    conversation_id = ""
    host = getattr(service, "_host", None)
    if host is not None:
        try:
            response = await host.request(
                to_node=on_node,
                namespace="terrarium.session",
                type="stores",
                body={"session_id": sid},
                timeout=30.0,
            )
            stores = response.get("stores") if isinstance(response, dict) else None
            if isinstance(stores, list) and stores:
                remote_session_path = str(stores[0].get("path") or "")
                conversation_id = str(stores[0].get("conversation_id") or "")
        except Exception as exc:
            logger.warning(
                "Failed to discover remote session store",
                session_id=sid,
                error=str(exc),
            )
    meta_for(service)[sid] = {
        "name": info.name,
        "config_path": config_path or "",
        "pwd": pwd or "",
        "created_at": _now_iso(),
        "on_node": on_node,
        # The host needs the worker identity to reconstruct remote Session handles.
        "creature_id": info.creature_id,
        "remote_session_path": remote_session_path,
        "conversation_id": conversation_id,
        # Cached model metadata keeps remote status readable during brief outages.
        "model": str(getattr(info, "model", "") or ""),
        "llm_name": str(getattr(info, "llm_name", "") or ""),
        "is_privileged": bool(getattr(info, "is_privileged", False)),
        "running": bool(defaults) or info.is_running,
        # Cached capability flags keep remote listings informative without
        # a live status fetch; older workers omit the field.
        "capabilities": normalize_capabilities(getattr(info, "capabilities", None)),
    }
    logger.info(
        "Remote creature session started",
        session_id=sid,
        creature_id=info.creature_id,
        on_node=on_node,
    )
    # Session and creature home-node fields must agree for routing and site UI.
    return Session(
        session_id=sid,
        name=info.name,
        creatures=[
            {
                "creature_id": info.creature_id,
                "name": info.name,
                "home_node": on_node,
                "running": bool(defaults) or info.is_running,
                "is_privileged": info.is_privileged,
                # An empty model denotes a deferred provider awaiting model selection.
                "model": getattr(info, "model", "") or "",
                # The canonical LLM identifier takes precedence over the display model.
                "llm_name": getattr(info, "llm_name", "") or "",
                "capabilities": normalize_capabilities(
                    getattr(info, "capabilities", None)
                ),
            }
        ],
        channels=[],
        # ``has_root`` describes recipe structure, not creature privilege.
        has_root=False,
        pwd=pwd or "",
        created_at=_now_iso(),
        config_path=config_path or "",
        home_node=on_node,
    )


def _resolve_engine_for_recipe(service: "TerrariumService") -> Terrarium:
    """Return an engine suitable for ``apply_recipe``.

    Standalone path: ``service.engine`` (same as :func:`as_engine`).
    Lab-host path: the host has no agent engine but exposes a
    ``coordination_engine``; the recipe applies there so the modal
    creates creatures locally on the host even when no worker is
    targeted.  Raises ``ValueError`` when neither is available (a
    lab-host built without a coordination engine — no place to put
    agents).
    """
    if hasattr(service, "connected_nodes"):
        coord = getattr(service, "coordination_engine", None)
        if coord is None:
            raise ValueError(
                "lab-host mode runs no host agent engine and no coordination "
                "engine is configured — recipe spawn has no host to target; "
                "deploy the recipe to a worker first"
            )
        return coord
    return as_engine(service)


async def start_terrarium(
    service: "TerrariumService",
    *,
    config_path: str | None = None,
    config: TerrariumConfig | None = None,
    pwd: str | None = None,
    name: str | None = None,
    llm: str | None = None,
    on_node: str = "_host",
    watched: bool = False,
) -> Session:
    """Apply a recipe into a fresh graph; start every creature.

    ``watched`` is the one of :func:`start_creature`.

    ``llm`` forwards to ``engine.apply_recipe`` so the
    ``TerrariumCreate.llm`` API field takes effect (previously ignored).

    In lab-host mode the host runs no agent engine but exposes a
    ``coordination_engine`` (a bare Terrarium kept for cross-node
    channel coordination).  ``as_engine`` would raise here — instead
    we apply the recipe against the coordination engine so the
    dashboard's "New Terrarium" modal still works without a worker
    target.  The recipe's creatures then live on the host's
    coordination engine; this is the only place we accept agents on
    that engine, and it is gated on the lab-host's explicit
    presence of one.
    """
    if isinstance(service, MultiNodeTerrariumService):
        return await _start_remote_terrarium(
            service,
            config_path=config_path,
            name=name,
            pwd=pwd,
            llm=llm,
            on_node=on_node,
            watched=watched,
        )

    defaults = session_defaults(watched)
    engine = _resolve_engine_for_recipe(service)
    if engine.host_resources:
        choose_login_of(llm)
    pwd = _normalize_pwd(pwd)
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
        io="none",
    )
    sid = graph.graph_id
    # In the order the recipe added them: a root starts last.
    members = [
        c for c in engine.list_creatures() if c.creature_id in graph.creature_ids
    ]
    created: str | None = None

    # Recipe sessions persist Studio-specific topology metadata.
    try:
        sess_dir = _session_dir()
        Path(sess_dir).mkdir(parents=True, exist_ok=True)
        path = Path(sess_dir) / f"{sid}.kohakutr"
        is_new = not path.exists()
        store = await open_owned_store(
            _open_recipe_store,
            path,
            session_id=sid,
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
        try:
            await engine.attach_session(sid, store)
        except BaseException:
            store.close(update_status=False)
            raise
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
        "name": (name.strip() if name and name.strip() else cfg.name),
        "config_path": config_path or "",
        "pwd": pwd or str(default_workdir()),
        "created_at": _now_iso(),
        "has_root": cfg.root is not None,
    }
    if name and name.strip():
        persist_session_name(service, sid, name.strip())
    # A lab host's coordination engine is not restored on boot; only local engines are tracked.
    if not hasattr(service, "connected_nodes"):
        _live.track(engine)
    _summary.track(engine)
    logger.info("Terrarium session started", session_id=sid)
    return _build_session_handle(engine, sid, meta_for(service))


def _open_recipe_store(path: Path, **meta: Any) -> SessionStore:
    """Open a recipe's session file and write its metadata (blocking)."""
    store = SessionStore(path, writer_lock=True)
    try:
        store.init_meta(**meta)
    except BaseException:
        store.close(update_status=False)
        raise
    return store


async def _undo_start(
    service: "TerrariumService",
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


async def _start_remote_terrarium(
    service: MultiNodeTerrariumService,
    *,
    config_path: str | None,
    name: str | None,
    pwd: str | None,
    llm: str | None,
    on_node: str,
    watched: bool,
) -> Session:
    """Delegate remote recipe startup to its worker-specific lifecycle."""
    return await remote_terrarium.start_remote_terrarium(
        service,
        config_path=config_path,
        name=name,
        pwd=pwd,
        llm=llm,
        on_node=on_node,
        watched=watched,
    )


def list_sessions(service: "TerrariumService") -> list[SessionListing]:
    """List every active session (one per graph).

    Includes both host-local graphs (walked off the engine) AND
    remote-hosted sessions tracked in ``_meta`` from a previous
    ``start_creature(... on_node="worker-X")`` call.  The remote
    branch trusts the meta entry's ``on_node`` field as proof the
    session exists; staleness gets reconciled when the controller
    fans out a ``service.list_creatures()`` round-trip.

    Cross-node clusters are FOLDED post-walk: when
    ``service._cluster_links`` records a pair of remote sids as
    cross-connected, the two per-spawn listings collapse into ONE
    listing addressed by the lex-smallest sid (matching the cluster
    id used by the runtime-graph snapshot fold). This is the studio-
    tier equivalent of the standalone-mode ``session_coord.apply_merge``
    fold — without it the user sees two rail entries after a cross-
    node connect.
    """
    # Standalone services expose local graphs; lab hosts rely on remote metadata.
    engine = host_engine_or_none(service)
    meta_registry = meta_for(service)
    out: list[SessionListing] = []
    seen: set[str] = set()
    for graph in engine.list_graphs() if engine is not None else []:
        meta = meta_registry.get(graph.graph_id, {})
        out.append(
            SessionListing(
                session_id=graph.graph_id,
                name=meta.get("name", graph.graph_id),
                running=True,
                creatures=len(graph.creature_ids),
                node_id=meta.get("on_node", "_host"),
            )
        )
        seen.add(graph.graph_id)
    # Remote metadata makes worker sessions visible, but membership still
    # determines liveness so disconnected workers do not leave zombie listings.
    connected: set[str] = set()
    connected_fn = getattr(service, "connected_nodes", None)
    # An empty membership set is authoritative when the service supports the
    # query; it means every worker is disconnected, not that liveness is unknown.
    have_membership = callable(connected_fn)
    if have_membership:
        try:
            connected = set(connected_fn())
        except Exception:  # pragma: no cover - defensive
            connected = set()
            have_membership = False
    for sid in list(meta_registry.keys()):
        meta = meta_registry.get(sid)
        if meta is None or sid in seen or not meta.get("on_node"):
            continue
        node = meta.get("on_node")
        if have_membership and node not in connected:
            # Purge metadata once its owning worker leaves membership.
            meta_registry.pop(sid, None)
            continue
        out.append(
            SessionListing(
                session_id=sid,
                name=meta.get("name", sid),
                running=True,
                creatures=1,
                node_id=meta.get("on_node", "_host"),
            )
        )
    return cluster_fold.fold_session_listings(out, service)


def get_session(service: "TerrariumService", session_id: str) -> Session:
    """Return a full :class:`Session` handle for a graph_id.

    Raises :class:`KeyError` if the session does not exist.  Remote
    sessions (created via ``start_creature(... on_node=...)``) are
    looked up in ``_meta`` and re-synthesised from there since the
    controller has no engine handle to walk.
    """
    # Cluster sessions are addressed through their primary member.
    session_id = cluster_fold.sid_to_primary(service).get(session_id, session_id)
    # Lab hosts reconstruct sessions from metadata because they have no agent engine.
    engine = host_engine_or_none(service)
    meta_registry = meta_for(service)
    if engine is not None and session_id in {g.graph_id for g in engine.list_graphs()}:
        return _build_session_handle(engine, session_id, meta_registry)
    meta = meta_registry.get(session_id)
    if meta is not None and meta.get("on_node"):
        home = meta.get("on_node", "_host") or "_host"
        # A cluster Session exposes every member creature while preserving each
        # creature's home node.
        clustered = cluster_fold.fold_session_creatures(
            service, session_id, meta_registry
        )
        if clustered is not None:
            return Session(
                session_id=session_id,
                name=meta.get("name", session_id),
                creatures=clustered,
                channels=[],
                has_root=False,
                pwd=meta.get("pwd", ""),
                created_at=meta.get("created_at", ""),
                config_path=meta.get("config_path", ""),
                home_node=home,
            )
        # Older metadata may lack the worker-side creature identity.
        cid = meta.get("creature_id") or session_id
        return Session(
            session_id=session_id,
            name=meta.get("name", session_id),
            creatures=[
                {
                    "creature_id": cid,
                    "name": meta.get("name", ""),
                    "home_node": home,
                    # Model metadata is cached at spawn and model switches.
                    "model": str(meta.get("model", "") or ""),
                    "llm_name": str(meta.get("llm_name", "") or ""),
                    "running": bool(meta.get("running", True)),
                    "is_privileged": bool(meta.get("is_privileged", False)),
                    "token_usage": dict(meta.get("token_usage") or {}),
                    "context_tokens": int(meta.get("context_tokens", 0) or 0),
                    "capabilities": normalize_capabilities(meta.get("capabilities")),
                }
            ],
            channels=[],
            # Root presence is a recipe property rather than a privilege flag.
            has_root=bool(meta.get("has_root", False)),
            pwd=meta.get("pwd", ""),
            created_at=meta.get("created_at", ""),
            config_path=meta.get("config_path", ""),
            home_node=home,
        )
    # Non-primary cluster IDs were normalized above, so this ID is unknown.
    raise KeyError(f"session {session_id!r} not found")


def update_remote_creature_model_meta(
    service: "TerrariumService",
    creature_id: str,
    *,
    model: str = "",
    llm_name: str = "",
) -> None:
    """Delegator — see :func:`remote_meta.update_remote_creature_model_meta`."""
    remote_meta.update_remote_creature_model_meta(
        meta_for(service), creature_id, model=model, llm_name=llm_name
    )


async def refresh_remote_creature_meta(
    service: "TerrariumService", session_id: str
) -> None:
    """Delegator — see :func:`remote_meta.refresh_remote_creature_meta`.

    Resolves cluster members via :mod:`cluster_fold` and forwards the
    list so the remote-meta module stays free of cluster-fold imports.
    """
    primary = cluster_fold.sid_to_primary(service).get(session_id)
    groups = cluster_fold.cluster_groups(service) if primary is not None else {}
    members: list[str] = list(groups.get(primary, set())) if primary is not None else []
    await remote_meta.refresh_remote_creature_meta(
        meta_for(service), service, session_id, cluster_members=members
    )


async def get_session_async(service: "TerrariumService", session_id: str) -> Session:
    """Async variant of :func:`get_session` that refreshes remote
    creature meta before returning (B3/B4 — tab-reopen path) and
    populates the cluster's channels by querying each member graph
    (B10 — cluster-folded sessions reported 0 channels)."""
    try:
        engine = host_engine_or_none(service)
        if engine is not None and session_id in {
            g.graph_id for g in engine.list_graphs()
        }:
            return _build_session_handle(engine, session_id, meta_for(service))
    except Exception:  # pragma: no cover - defensive
        pass
    await refresh_remote_creature_meta(service, session_id)
    sess = get_session(service, session_id)
    # Prefer the live cluster roster so newly spawned peers appear before metadata sync.
    live = await cluster_fold.refresh_cluster_creatures_live(service, session_id)
    if live:
        pid = cluster_fold.sid_to_primary(service).get(session_id, session_id)
        folded = _fold_session_creatures(service, pid, live_creatures=live)
        if folded:
            sess.creatures = folded
    # Multi-node clusters have no shared host environment, so channel discovery
    # fans out across members and deduplicates by name.
    primary = cluster_fold.sid_to_primary(service).get(session_id, session_id)
    groups = cluster_fold.cluster_groups(service)
    member_sids = groups.get(primary, {primary})
    channels: list[dict] = []
    seen: set[str] = set()
    for sid in sorted(member_sids):
        try:
            chs = await service.list_channels(sid)
        except (KeyError, Exception):  # noqa: BLE001 — best-effort union
            continue
        for ch in chs or ():
            name = getattr(ch, "name", None) or (
                ch.get("name") if isinstance(ch, dict) else None
            )
            if not name or name in seen:
                continue
            seen.add(name)
            if isinstance(ch, dict):
                channels.append(ch)
            else:
                channels.append(
                    {
                        "name": name,
                        "channel_type": getattr(ch, "channel_type", "broadcast"),
                        "description": getattr(ch, "description", ""),
                    }
                )
    if channels:
        sess.channels = channels
    return sess


def rename_session(service: "TerrariumService", session_id: str, name: str) -> Session:
    """Update the display name of a session. When the session has a
    single creature, the creature is shown under it too.

    Lab-host path: the session lives on a worker, so we cannot reach
    in and mutate the live ``Creature``.  We update the host-side
    ``_meta`` (which drives the rail label) and synthesise the
    Session handle from there.  The worker-side agent keeps its
    config name — a known limitation until a Protocol-level rename
    verb exists.
    """
    name = (name or "").strip()
    if not name:
        raise ValueError("name must not be empty")
    engine = host_engine_or_none(service)
    meta_registry = meta_for(service)
    if engine is not None and session_id in {g.graph_id for g in engine.list_graphs()}:
        meta = meta_registry.setdefault(session_id, {})
        meta["name"] = name
        graph = next(g for g in engine.list_graphs() if g.graph_id == session_id)
        if len(graph.creature_ids) == 1:
            for cid in graph.creature_ids:
                try:
                    creature = engine.get_creature(cid)
                except KeyError:
                    continue
                show_creature_as(engine, creature, name)
                break
        persist_session_name(service, session_id, name)
        return _build_session_handle(engine, session_id, meta_registry)
    # Remote sessions can update only host-side metadata until rename is service-routed.
    meta = meta_registry.get(session_id)
    if meta is None:
        raise KeyError(f"session {session_id!r} not found")
    meta["name"] = name
    return get_session(service, session_id)


def _persist_cluster_members_to_mirror(service, session_id):
    """Thin delegator — see ``cluster_fold.persist_cluster_members_to_mirror``."""
    cluster_fold.persist_cluster_members_to_mirror(
        service, session_id, Path(_session_dir()) / "mirror"
    )


async def stop_session(service: "TerrariumService", session_id: str) -> None:
    """Stop a runtime while keeping the conversation open and dormant."""
    await _stop.stop_session(
        service,
        session_id,
        meta=meta_for(service),
        session_stores=stores_for(service),
        mirror_dir=Path(_session_dir()) / "mirror",
        index_hooks=_index_hooks.registry(),
    )


async def end_session(service: "TerrariumService", session_id: str) -> None:
    """Explicitly end a conversation and remove its runtime."""
    await _stop.stop_session(
        service,
        session_id,
        meta=meta_for(service),
        session_stores=stores_for(service),
        mirror_dir=Path(_session_dir()) / "mirror",
        index_hooks=_index_hooks.registry(),
        end_conversation=True,
    )


async def add_creature(
    service: "TerrariumService",
    session_id: str,
    config: CreatureConfig,
    *,
    is_privileged: bool | None = None,
    start: bool = True,
    watched: bool = False,
) -> str:
    """Hot-plug a creature into an existing session.  Returns creature_id.

    The creature runs in the session's working folder, is bound to the
    session's store and wired onto its ``listen_channels`` /
    ``send_channels`` (which must exist) before it starts, so every event
    persists and resume keeps it; any failure removes it again.

    Lab-host path: the session lives on a worker, so the spawn routes
    through ``service.add_creature(..., on_node=<worker>)``. Only a
    path-form config crosses the wire; inline config data or channel
    wiring in the config raise ``InvalidRequestError``.

    The creature joins the session's member group, so it stays in the
    session until removed. ``is_privileged`` None makes it privileged, as any
    creature the user adds.
    """
    pwd = session_pwd(service, session_id)
    engine = host_engine_or_none(service)
    if engine is not None:
        if session_id not in {g.graph_id for g in engine.list_graphs()}:
            raise NotFoundError(f"session {session_id!r} not found")
        creature = await engine.add_creature(
            config,
            graph=session_id,
            is_privileged=is_privileged,
            start=False,
            pwd=pwd,
            io="none",
        )
        try:
            # The existing graph store is reused, and its config type must be resumable.
            await attach_session_store_for_creature(
                service, creature, config_type="agent"
            )
            for direction, channels in (
                ("listen", config.listen_channels),
                ("send", config.send_channels),
            ):
                for channel in channels or ():
                    await service.wire_creature(
                        session_id, creature.creature_id, channel, direction
                    )
            if watched:
                await initialize_modules(service, creature.creature_id, gate_defaults())
            if start:
                await engine.start(creature.creature_id)
        except BaseException:
            await engine.remove_creature(creature.creature_id, split=False)
            raise
        await engine.enroll_members(session_id)
        return creature.creature_id

    meta = meta_for(service).get(session_id)
    if meta is None or not meta.get("on_node"):
        raise NotFoundError(f"session {session_id!r} not found")
    data = getattr(config, "config_data", None) or {}
    path_only = set(data) <= {"name", "base_config"} and data.get("base_config")
    if not path_only or config.listen_channels or config.send_channels:
        raise InvalidRequestError(
            "a worker-hosted session takes a config path only; wire channels after adding"
        )
    info = await service.add_creature(
        data["base_config"],
        graph_id=session_id,
        on_node=meta["on_node"],
        name=config.name,
        is_privileged=is_privileged,
        start=start and not watched,
        pwd=pwd,
        enroll=True,
    )
    if watched:
        await initialize_modules(service, info.creature_id, gate_defaults())
        if start:
            await service.start_creature(info.creature_id)
    return info.creature_id


def list_creatures(service: "TerrariumService", session_id: str) -> list[dict]:
    """List every creature currently in a session.

    Each entry is annotated with ``home_node`` so the frontend can
    show a site chip without cross-referencing the runtime graph.

    Local-graph path: walk ``engine.list_graphs()`` and read each
    creature off the host engine.  ``home_node`` reflects the
    service's ``_home`` registry when present, else falls back to
    ``service.node_id`` / ``_host``.

    Remote-graph path: the host engine has no entry for the graph,
    but the lifecycle ``_meta`` registry remembers the remote spawn
    and we synthesise a one-creature listing from it.  Without this
    fallback the route 404s for every worker-spawned session.
    """
    # Lab hosts skip local graph lookup and use remote metadata.
    engine = host_engine_or_none(service)
    graph = None
    if engine is not None:
        for g in engine.list_graphs():
            if g.graph_id == session_id:
                graph = g
                break

    if graph is not None:
        home_lookup = getattr(service, "_home", None)
        default_home = getattr(service, "node_id", None) or "_host"
        out: list[dict] = []
        for cid in graph.creature_ids:
            try:
                c = engine.get_creature(cid)
            except KeyError:
                continue
            status = c.get_status()
            if isinstance(home_lookup, dict) and cid in home_lookup:
                status["home_node"] = home_lookup[cid]
            else:
                status["home_node"] = default_home
            out.append(status)
        return out

    # Remote-spawn metadata supplies the listing when no local graph exists.
    meta = meta_for(service).get(session_id)
    if meta is not None and meta.get("on_node"):
        home = meta.get("on_node", "_host") or "_host"
        return [
            {
                "creature_id": meta.get("creature_id") or session_id,
                "agent_id": meta.get("creature_id") or session_id,
                "name": meta.get("name", ""),
                "graph_id": session_id,
                "running": bool(meta.get("running", True)),
                "home_node": home,
                "is_privileged": bool(meta.get("is_privileged", False)),
                # Cached model metadata keeps remote creature listings informative.
                "model": str(meta.get("model", "") or ""),
                "llm_name": str(meta.get("llm_name", "") or ""),
                "token_usage": dict(meta.get("token_usage") or {}),
                "context_tokens": int(meta.get("context_tokens", 0) or 0),
                "capabilities": normalize_capabilities(meta.get("capabilities")),
            }
        ]
    raise KeyError(f"session {session_id!r} not found")


async def remove_creature(
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    *,
    subtree: bool = False,
) -> bool:
    """Remove a creature from a running session.

    The creatures it spawned stay and go to its own creator; ``subtree=True``
    removes them as well.

    Lab-host path: route through ``service.remove_creature`` so the
    worker hosting the creature gets the removal RPC.  Without this
    branch the helper would call ``as_engine(service)`` and 500 in
    lab-host mode.
    """
    engine = host_engine_or_none(service)
    if engine is not None:
        if session_id not in {g.graph_id for g in engine.list_graphs()}:
            raise KeyError(f"session {session_id!r} not found")
        try:
            creature = engine.get_creature(creature_id)
        except KeyError:
            return False
        if creature.graph_id != session_id:
            return False
        await engine.remove_creature(creature_id, subtree=subtree)
        return True

    # Remote removal requires tracked ownership and service routing to the worker.
    meta = meta_for(service).get(session_id)
    if meta is None or not meta.get("on_node"):
        raise KeyError(f"session {session_id!r} not found")
    try:
        creature = await service.get_creature_info(creature_id)
        if creature is None or creature.graph_id != session_id:
            return False
        await service.remove_creature(creature_id, subtree=subtree)
    except KeyError:
        return False
    return True


def _build_session_handle(
    engine: Terrarium,
    session_id: str,
    meta_registry: dict[str, dict[str, Any]] | None = None,
) -> Session:
    """Build a :class:`Session` handle from a live graph.

    ``meta_registry`` is the caller's per-runtime meta dict (see
    :mod:`studio.sessions.registry`); falls back to the engine's own
    registry — correct for every standalone path, where service and
    engine share one anchor.
    """
    graph = None
    for g in engine.list_graphs():
        if g.graph_id == session_id:
            graph = g
            break
    if graph is None:
        raise KeyError(f"session {session_id!r} not found")

    if meta_registry is None:
        meta_registry = meta_for(engine)
    meta = meta_registry.get(session_id, {})
    home_node = meta.get("on_node", "_host") or "_host"
    creatures: list[dict] = []
    for cid in graph.creature_ids:
        try:
            c = engine.get_creature(cid)
        except KeyError:
            continue
        status = c.get_status()
        # Every creature in a graph shares the graph's home site.
        status["home_node"] = home_node
        creatures.append(status)

    channels: list[dict] = []
    env = engine._environments.get(session_id)
    if env is not None:
        channels = env.shared_channels.get_channel_info()

    return Session(
        session_id=session_id,
        name=meta.get("name", session_id),
        creatures=creatures,
        channels=channels,
        created_at=meta.get("created_at", ""),
        config_path=meta.get("config_path", ""),
        pwd=meta.get("pwd", ""),
        has_root=meta.get("has_root", False),
        home_node=home_node,
    )


async def find_session_for_creature(
    service: "TerrariumService", creature_id: str
) -> str | None:
    """Look up the session_id (graph_id) hosting a creature.

    Routes through the :class:`TerrariumService` Protocol — NOT a local
    engine reach-in — so a creature living on a worker node resolves
    just like a host-local one. ``as_engine(service)`` would only ever
    see the host's own engine and 404 every remote creature.
    """
    info = await service.get_creature_info(creature_id)
    return info.graph_id if info is not None else None
