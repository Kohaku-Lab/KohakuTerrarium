"""Manage Studio sessions backed by Terrarium graphs.

A standalone creature starts in a new single-creature graph, while a terrarium
recipe populates one graph with all configured creatures. Per-creature behavior
is implemented by the sibling ``creature_*.py`` modules.
"""

from pathlib import Path
from typing import Any

import kohakuterrarium.studio.node.sessions.members as _node_members
import kohakuterrarium.studio.node.sessions.recipe as _node_recipe
import kohakuterrarium.studio.node.sessions.start as _node_start
import kohakuterrarium.studio.node.sessions.stopping as _node_stopping
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.external.access import normalize_capabilities
from kohakuterrarium.studio._runtime import local_service
from kohakuterrarium.studio.node.find import (
    find_creature,  # noqa: F401 — re-export for external callers
)
from kohakuterrarium.studio.node.sessions.handles import (
    has_session,
    session_creatures,
    session_handle,
    session_listings,
)
from kohakuterrarium.studio.sessions import remote_meta, remote_terrarium
from kohakuterrarium.studio.sessions.cluster import fold as cluster_fold
from kohakuterrarium.studio.sessions.handles import (  # noqa: F401 — re-exports
    Session,
    SessionListing,
    now_iso,
)
from kohakuterrarium.studio.sessions.module_defaults import (
    initialize_modules,
    session_defaults,
)
from kohakuterrarium.studio.sessions.naming import (  # noqa: F401 — re-exports
    persist_session_name,
    rename_remote_creature,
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
from kohakuterrarium.studio.sessions.stop import remote as _stop
from kohakuterrarium.studio.sessions.store_attach import (
    attach_session_store_for_creature,  # noqa: F401 — re-export
)
from kohakuterrarium.studio.sessions.store_attach import session_dir as _session_dir
from kohakuterrarium.studio.setup.approvals import gate_defaults
from kohakuterrarium.terrarium import TerrariumService
from kohakuterrarium.terrarium.config import CreatureConfig, TerrariumConfig
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


# Session metadata and stores are scoped to the runtime anchor so independent
# engines or services in one process cannot share bookkeeping.

# Preserve private aliases used by compatibility callers and tests.
_cluster_groups = cluster_fold.cluster_groups
_sid_to_primary = cluster_fold.sid_to_primary
_fold_session_listings = cluster_fold.fold_session_listings


def _build_session_handle(engine, session_id, _meta_registry=None) -> Session:
    return session_handle(engine, session_id)


def _fold_session_creatures(service, primary_sid, *, live_creatures=None):
    return cluster_fold.fold_session_creatures(
        service, primary_sid, meta_for(service), live_creatures=live_creatures
    )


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
    if on_node == "_host":
        here = local_service(service)
        if here is None:
            # Lab hosts coordinate workers but do not run agents themselves.
            raise ValueError(
                "lab-host mode runs no agents on the host — spawn on a "
                "worker node (pass on_node=<worker name>)"
            )
        return await _node_start.start_creature(
            here,
            config_path=config_path,
            config=config,
            llm=llm,
            pwd=pwd,
            name=name,
            watched=watched,
        )

    defaults = session_defaults(watched)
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
        "created_at": now_iso(),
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
        created_at=now_iso(),
        config_path=config_path or "",
        home_node=on_node,
    )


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

    A multi-node service starts the recipe on the worker ``on_node``.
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

    return await _node_start.start_terrarium(
        local_service(service),
        config_path=config_path,
        config=config,
        pwd=pwd,
        name=name,
        llm=llm,
        watched=watched,
    )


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
    here = local_service(service)
    meta_registry = meta_for(service)
    out = session_listings(here.engine) if here is not None else []
    seen = {listing.session_id for listing in out}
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
    here = local_service(service)
    if here is not None and has_session(here.engine, session_id):
        return session_handle(here.engine, session_id)
    meta_registry = meta_for(service)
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
    here = local_service(service)
    if here is not None and has_session(here.engine, session_id):
        return session_handle(here.engine, session_id)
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
    here = local_service(service)
    if here is not None and has_session(here.engine, session_id):
        return _node_members.rename_session(here, session_id, name)
    meta_registry = meta_for(service)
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


def rename_creature(service: "TerrariumService", creature_id: str, name: str) -> dict:
    """Rename a creature and return its status; a solo one's session goes with it."""
    here = local_service(service)
    if here is not None:
        return _node_members.rename_creature(here, creature_id, name)
    return rename_remote_creature(service, creature_id, name)


async def stop_session(service: "TerrariumService", session_id: str) -> None:
    """Stop a runtime while keeping the conversation open and dormant."""
    await _stop_session(service, session_id, end_conversation=False)


async def end_session(service: "TerrariumService", session_id: str) -> None:
    """Explicitly end a conversation and remove its runtime."""
    await _stop_session(service, session_id, end_conversation=True)


async def _stop_session(service, session_id: str, *, end_conversation: bool) -> None:
    here = local_service(service)
    if here is not None:
        await _node_stopping.stop_session(
            here, session_id=session_id, end_conversation=end_conversation
        )
        return
    await _stop.stop_session(
        service,
        session_id,
        meta=meta_for(service),
        mirror_dir=Path(_session_dir()) / "mirror",
        end_conversation=end_conversation,
    )


async def apply_recipe_to_session(
    service: "TerrariumService", session_id: str, *, config_path: str
) -> list[str]:
    """Add a recipe's channels and creatures to a session; returns the new ids.

    Sessions on other machines take no recipe.
    """
    here = local_service(service)
    if here is not None:
        return await _node_recipe.apply_recipe(
            here, session_id=session_id, config_path=config_path
        )
    if (meta_for(service).get(session_id) or {}).get("on_node"):
        raise InvalidRequestError(
            "merging a recipe into a worker-hosted session is not supported"
        )
    raise NotFoundError(f"session {session_id!r} not found")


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
    here = local_service(service)
    if here is not None:
        return await _node_members.add_creature(
            here,
            session_id,
            config,
            is_privileged=is_privileged,
            start=start,
            watched=watched,
        )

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
        pwd=session_pwd(service, session_id),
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
    here = local_service(service)
    if here is not None and has_session(here.engine, session_id):
        return session_creatures(here.engine, session_id, node_id=here.node_id)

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
    here = local_service(service)
    if here is not None:
        return await _node_members.remove_creature(
            here, session_id, creature_id, subtree=subtree
        )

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
