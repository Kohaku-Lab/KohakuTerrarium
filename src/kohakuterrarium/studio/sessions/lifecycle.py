"""Manage Studio sessions backed by Terrarium graphs.

A standalone creature starts in a new single-creature graph, while a terrarium
recipe populates one graph with all configured creatures. Per-creature behavior
is implemented by the sibling ``creature_*.py`` modules.
"""

import asyncio
from contextlib import suppress
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.serde import pack_agent_config, stringify_paths
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.external.access import normalize_capabilities
from kohakuterrarium.studio.node.find import (
    find_creature,  # noqa: F401 — re-export for external callers
)
from kohakuterrarium.studio.node.sessions.handles import session_handle
from kohakuterrarium.studio.node.sessions.here import (
    ask_here,
    creatures_here,
    directory_of,
    is_coming_here,
    is_creature_here,
    is_session_here,
    listings_here,
    runs_here,
    session_here,
    session_of_creature,
    successor_here,
)
from kohakuterrarium.studio.node.sessions.stopping import leave_closed
from kohakuterrarium.studio.persistence.given_names import give_name
from kohakuterrarium.studio.persistence.one_resume import one_end, one_resume
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions import remote_meta, remote_terrarium
from kohakuterrarium.studio.sessions.cluster import fold as cluster_fold
from kohakuterrarium.studio.sessions.cluster.statuses import (
    filled,
    statuses_elsewhere,
)
from kohakuterrarium.studio.sessions.handles import (  # noqa: F401 — re-exports
    Session,
    SessionListing,
    channel_row,
    now_iso,
    with_root,
)
from kohakuterrarium.studio.sessions.module_defaults import (
    initialize_modules,
    session_defaults,
)
from kohakuterrarium.studio.sessions.naming import (  # noqa: F401 — re-exports
    free_in_team,
    of_team,
    keep_suggested_name,
    mark_name_chosen,
    name_team,
    persist_session_name,
    rename_remote_creature,
    rename_remote_session,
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
from kohakuterrarium.studio.sessions.rejoined import follow_sessions
from kohakuterrarium.studio.sessions.started_elsewhere import (
    learn_start,
    saved_there,
    started_as,
)
from kohakuterrarium.studio.sessions.stop import remote as _stop
from kohakuterrarium.studio.sessions.store_attach import (
    attach_session_store_for_creature,  # noqa: F401 — re-export
)
from kohakuterrarium.studio.sessions.store_attach import mirror_dir
from kohakuterrarium.studio.sessions.undone_start import cut_off_told, undone_on_failure
from kohakuterrarium.studio.setup.approvals import gate_defaults
from kohakuterrarium.terrarium import TerrariumService
from kohakuterrarium.terrarium.config import CreatureConfig, TerrariumConfig
from kohakuterrarium.terrarium.graph.topology import successor
from kohakuterrarium.terrarium.multi_node.claims import ids_taken
from kohakuterrarium.terrarium.multi_node.cluster import session_scope
from kohakuterrarium.terrarium.multi_node.record import is_being_resumed, record_of
from kohakuterrarium.terrarium.multi_node.replication import forget_graphs
from kohakuterrarium.terrarium.multi_node.routing import unheard_creature
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.terrarium.multi_node.stopped_sessions import (
    absent_sessions,
    keep_running,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


# Session metadata and stores are scoped to the runtime anchor so independent
# engines or services in one process cannot share bookkeeping.


def _build_session_handle(engine, session_id, _meta_registry=None) -> Session:
    return session_handle(engine, session_id)


def _fold_session_creatures(service, primary_sid):
    return cluster_fold.fold_session_creatures(service, primary_sid, meta_for(service))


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
    comes_back: bool = True,
    name_suggested: bool = False,
    sent: str = "",
) -> Session:
    """Create and start a standalone creature.  Returns a Session handle.

    ``watched`` says that a person sees the session, who may be asked before
    it changes something. Without ``comes_back`` a start on this computer that is cut
    off is not taken up again by KT: whoever asked for it starts anew.
    ``name_suggested`` says that nobody typed ``name``.

    ``config_path`` may be a path or a ``@pkg/...`` reference; ``config``
    is an already-loaded :class:`AgentConfig`.  Exactly one is required.

    ``on_node`` (default ``"_host"``) selects the runtime node.  For a
    remote worker, package references resolve against that worker's
    installed packages. Filesystem paths must be worker-side absolute
    paths; host-local files can first be copied via
    ``POST /api/nodes/{node_id}/deploy/creature``. ``sent`` is the folder there
    that was sent for this creature; a limited account may read it.
    """
    if on_node == "_host":
        if not runs_here(service):
            raise ValueError("this service has no engine of its own; pass on_node")
        if config is not None and directory_of(service) is not None:
            config = pack_agent_config(config)
        with cut_off_told(service, on_node, asked=False):
            started = await ask_here(
                service,
                "sessions.start_creature",
                config_path=config_path,
                config=config,
                llm=llm,
                pwd=pwd,
                name=name,
                watched=watched,
                comes_back=comes_back,
            )
        if name and not name_suggested:
            await mark_name_chosen(service, started["session_id"], on_node)
        return Session(**started)

    defaults = session_defaults(watched)
    # Remote creation is service-routed; the worker attaches its session store
    # and the controller synthesizes a Session from the returned identity.
    spawn_payload: Any = config if config is not None else config_path
    if spawn_payload is None:
        raise ValueError("Must provide config_path or config")
    # Package references are resolved against the worker's installed packages.
    with cut_off_told(service, on_node, asked=False):
        info = await service.add_creature(
            spawn_payload,
            is_privileged=True,
            pwd=pwd,
            llm=llm,
            on_node=on_node,
            name=name.strip() if name and name.strip() else None,
            defaults=defaults,
            deployed=sent,
        )
    sid = info.graph_id
    if defaults and not info.prepared:
        await _start_added(service, info.creature_id, defaults, on_node)
    remote_session_path, conversation_id = await saved_there(service, on_node, sid)
    called = started_as(service, sid, info.name)
    meta_for(service)[sid] = {
        "name": called,
        "config_path": config_path or "",
        "pwd": pwd or "",
        "created_at": now_iso(),
        "on_node": on_node,
        # The host needs the worker identity to reconstruct remote Session handles.
        "creature_id": info.creature_id,
        "creature_name": info.name,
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
    renamed = called != info.name
    if name or renamed:
        typed = renamed or not name_suggested
        note = mark_name_chosen if typed else keep_suggested_name
        await note(service, sid, on_node)
    logger.info(
        "Remote creature session started",
        session_id=sid,
        creature_id=info.creature_id,
        on_node=on_node,
    )
    # Session and creature home-node fields must agree for routing and site UI.
    return Session(
        session_id=sid,
        name=called,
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


async def _take_back(service: Any, creature_id: str) -> None:
    with suppress(KeyError):  # it is not there any more
        await service.remove_creature(creature_id)


async def _start_added(
    service: Any,
    creature_id: str,
    defaults: dict[str, Any],
    on_node: str,
    *,
    start: bool = True,
    joins: bool = False,
) -> None:
    """Do for a worker too old to do it what :attr:`CreatureInfo.prepared` says."""
    with cut_off_told(service, on_node, joins=joins):
        async with undone_on_failure(lambda: _take_back(service, creature_id)):
            await initialize_modules(service, creature_id, defaults)
            if start:
                with cut_off_told(service, on_node, joins=joins):
                    await service.start_creature(creature_id)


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
    name_suggested: bool = False,
) -> Session:
    """Apply a recipe into a fresh graph; start every creature.

    ``watched`` and ``name_suggested`` are those of :func:`start_creature`.

    ``on_node`` is this computer or a connected worker.
    """
    if on_node != "_host" and isinstance(service, MultiNodeTerrariumService):
        session = await _start_remote_terrarium(
            service,
            config_path=config_path,
            name=name,
            pwd=pwd,
            llm=llm,
            on_node=on_node,
            watched=watched,
        )
        if name and not name_suggested:
            await mark_name_chosen(service, session.session_id, on_node)
        return session

    with cut_off_told(service, "_host", asked=False):
        started = await ask_here(
            service,
            "sessions.start_terrarium",
            config_path=config_path,
            config=config,
            pwd=pwd,
            name=name,
            llm=llm,
            watched=watched,
            apart=ids_taken(service),
        )
    if name and not name_suggested:
        await mark_name_chosen(service, started["session_id"], on_node)
    return Session(**started)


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

    Includes both the graphs of this computer (walked off its engine) AND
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
    tier equivalent of the ``session_coord.apply_merge`` fold of one engine —
    without it the user sees two rail entries after a cross-node connect.

    A session that is still being resumed is not listed: creatures of it are missing.
    """
    meta_registry = meta_for(service)
    out = listings_here(service)
    coming = {one.session_id for one in out if is_coming_here(service, one.session_id)}
    seen = {listing.session_id for listing in out}
    for sid in list(meta_registry.keys()):
        meta = meta_registry.get(sid)
        if meta is None or sid in seen or not meta.get("on_node"):
            continue
        if remote_meta.is_missing(service, sid, meta):
            continue
        out.append(
            SessionListing(
                session_id=sid,
                name=meta.get("name", sid),
                running=True,
                creatures=len(cluster_fold.worker_creatures(service, sid, meta)),
                node_id=meta.get("on_node", "_host"),
            )
        )
    listings = cluster_fold.fold_session_listings(out, service)
    if coming:
        listings = [
            one
            for one in listings
            if coming.isdisjoint(session_scope(service, one.session_id))
        ]
    record = record_of(service)
    if not (record.left or record.returns.failed or record.returns.had):
        return listings
    return [
        replace(
            one,
            creatures=one.creatures
            + len(cluster_fold.absent_members(service, one.session_id)),
        )
        for one in listings
    ]


def is_coming(service: "TerrariumService", session_id: str) -> bool:
    """Whether a part of a session on this computer is still being resumed."""
    return any(
        is_coming_here(service, one) for one in session_scope(service, session_id)
    )


def get_session(service: "TerrariumService", session_id: str) -> Session:
    """Return a full :class:`Session` handle for a graph_id.

    Raises :class:`KeyError` if the session does not exist.  Remote
    sessions (created via ``start_creature(... on_node=...)``) are
    looked up in ``_meta`` and re-synthesised from there since the
    controller has no engine handle to walk. A team has the id and the name of its
    first session, and is where :func:`cluster_fold.home_member` is.
    """
    # Cluster sessions are addressed through their primary member.
    session_id = cluster_fold.sid_to_primary(service).get(session_id, session_id)
    meta_registry = meta_for(service)
    if is_session_here(service, session_id):
        session = session_here(service, session_id)
        team = cluster_fold.fold_session_creatures(service, session_id, meta_registry)
        if team is not None:
            session.creatures = team
        return session
    meta = meta_registry.get(session_id)
    if meta is not None and meta.get("on_node"):
        home = meta.get("on_node", "_host") or "_host"
        if remote_meta.is_missing(service, session_id, meta):
            raise remote_meta.missing_error(service, session_id, meta)
        # A cluster Session exposes every member creature while preserving each
        # creature's home node.
        clustered = cluster_fold.fold_session_creatures(
            service, session_id, meta_registry
        )
        if clustered is not None:
            place = cluster_fold.home_member(service, session_id)
            name = meta.get("name", session_id)
            if is_session_here(service, place):
                session = session_here(service, place)
                return replace(
                    session, session_id=session_id, name=name, creatures=clustered
                )
            began = meta_registry[place]
            return Session(
                session_id=session_id,
                name=name,
                creatures=clustered,
                channels=[],
                has_root=bool(began.get("has_root", False)),
                pwd=began.get("pwd", ""),
                created_at=began.get("created_at", ""),
                config_path=began.get("config_path", ""),
                home_node=began["on_node"],
            )
        return Session(
            session_id=session_id,
            name=meta.get("name", session_id),
            creatures=cluster_fold.worker_creatures(service, session_id, meta),
            channels=[],
            # Root presence is a recipe property rather than a privilege flag.
            has_root=bool(meta.get("has_root", False)),
            pwd=meta.get("pwd", ""),
            created_at=meta.get("created_at", ""),
            config_path=meta.get("config_path", ""),
            home_node=home,
        )
    if (away := record_of(service).holder(session_id)) is not None:
        raise KeyError(f"machine {away!r} is not connected")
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
    """Ask the workers of a session, and of its team, what they run now."""
    known = meta_for(service)
    nodes = {
        (known.get(sid) or {}).get("on_node")
        for sid in session_scope(service, session_id)
    }
    if nodes := nodes & set(getattr(service, "connected_nodes", tuple)()):
        await follow_sessions(service, nodes=nodes)


async def get_session_async(service: "TerrariumService", session_id: str) -> Session:
    """Async variant of :func:`get_session` that refreshes remote
    creature meta before returning (B3/B4 — tab-reopen path) and
    populates the cluster's channels by querying each member graph
    (B10 — cluster-folded sessions reported 0 channels).

    It has the creatures whose machine is away too, see :func:`absent_rows`. When
    that of ``session_id`` is, the session is the rest of its team.
    """
    session_id = _reachable_part(service, session_id)
    session = await _present_session(service, session_id)
    absent = cluster_fold.absent_members(service, session_id)
    session.creatures = with_root([*session.creatures, *absent])
    return session


def away_session(service: "TerrariumService", session_id: str) -> Session:
    """A session whose machine is away, with its team, as it was known last.

    Raises :class:`KeyError` when no machine is away with it.
    """
    record = record_of(service)
    _, session_id = record.away.get(session_id, ("", session_id))
    rows = cluster_fold.absent_members(service, session_id)
    lead = next((row for row in rows if row["graph_id"] == session_id), None)
    if lead is None:
        raise KeyError(f"no machine is away with session {session_id!r}")
    meta = meta_for(service).get(session_id) or {}
    names = {
        name
        for row in rows
        for name in (*row["listen_channels"], *row["send_channels"])
    }
    return Session(
        session_id=session_id,
        name=meta.get("name") or lead["name"],
        creatures=with_root(rows),
        channels=[{"name": name, "type": "broadcast"} for name in sorted(names)],
        has_root=bool(meta.get("has_root", False)),
        pwd=meta.get("pwd", ""),
        created_at=meta.get("created_at", ""),
        config_path=meta.get("config_path", ""),
        home_node=lead["home_node"],
    )


def _reachable_part(service: "TerrariumService", session_id: str) -> str:
    """``session_id``, or a part of its team that runs while its machine is away or has
    not brought it back."""
    record = record_of(service)
    missed = {graph_id for _node, graph_id in record.awaited}

    def runs(one: str) -> bool:
        return record.holder(one) is None and one not in missed

    if runs(session_id):
        return session_id
    known = meta_for(service)
    there = (
        one
        for one in sorted(record.team_of(service, session_id))
        if runs(one) and (one in known or is_session_here(service, one))
    )
    return next(there, session_id)


async def _present_session(service: "TerrariumService", session_id: str) -> Session:
    if is_session_here(service, session_id) and session_scope(service, session_id) == {
        session_id
    }:
        return session_here(service, session_id)
    _, statuses = await asyncio.gather(
        refresh_remote_creature_meta(service, session_id),
        statuses_elsewhere(service, session_scope(service, session_id)),
    )
    sess = get_session(service, session_id)
    sess.creatures = [
        filled(row, statuses.get(row["creature_id"])) for row in sess.creatures
    ]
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
                channels.append(channel_row(ch))
    if channels:
        sess.channels = channels
    return sess


async def rename_session(
    service: "TerrariumService", session_id: str, name: str
) -> Session:
    """Change the display name of a session; its creatures keep theirs.

    One that a machine is just getting gets the name once it runs there.
    """

    async def rename() -> Session:
        async with one_resume(*_being_resumed(service, session_id)):
            return await _rename_session_now(service, session_id, name)

    soon = Session(session_id=session_id, name=(name or "").strip())
    return await give_name(session_id, soon.name, rename(), soon)


async def _rename_session_now(
    service: "TerrariumService", session_id: str, name: str
) -> Session:
    name = (name or "").strip()
    if not name:
        raise ValueError("name must not be empty")
    if is_session_here(service, session_id):
        renamed = await ask_here(
            service,
            "sessions.rename",
            session_id=session_id,
            name=name,
        )
        await name_team(service, session_id, name)
        return Session(**renamed)
    await learn_start(service, session_id)
    await rename_remote_session(service, session_id, name)
    await name_team(service, session_id, name)
    return get_session(service, session_id)


async def rename_creature(
    service: "TerrariumService", creature_id: str, name: str
) -> dict:
    """Rename a creature and return its status.

    A session it is alone in goes with it while that is called like the creature.

    The name of its machine follows when a teammate on another one has it already. One
    whose session a machine is just getting gets the name once it runs there.
    """

    async def rename() -> dict:
        async with one_resume(
            *_being_resumed(service, _missed_graph(service, creature_id))
        ):
            return await _rename_creature_now(service, creature_id, name)

    soon = {"creature_id": creature_id, "name": (name or "").strip()}
    return await give_name(creature_id, soon["name"], rename(), soon)


async def _rename_creature_now(
    service: "TerrariumService", creature_id: str, name: str
) -> dict:
    if is_creature_here(service, creature_id):
        name = free_in_team(service, creature_id, (name or "").strip())
        return await ask_here(
            service,
            "sessions.rename_creature",
            creature_id=creature_id,
            name=name,
            **of_team(service, creature_id=creature_id),
        )
    return await rename_remote_creature(service, creature_id, name)


async def set_look(
    service: "TerrariumService", creature_id: str, look: str
) -> dict[str, str]:
    """Show a creature of any machine with another look, from now on."""
    asked = {"creature_id": creature_id, "look": look}
    async with one_resume(
        *_being_resumed(service, _missed_graph(service, creature_id))
    ):
        if is_creature_here(service, creature_id):
            return await ask_here(service, "sessions.set_look", **asked)
        return await service.node_call("sessions.set_look", asked, creature=creature_id)


async def stop_session(
    service: "TerrariumService", session_id: str
) -> list[dict[str, str]]:
    """Stop a runtime while keeping the conversation open and dormant.

    Returns the ``name`` and ``machine`` of each part that stops once its machine is
    back. Until then :func:`keep_session` takes that back.
    """
    return await _stop_session(service, session_id, end_conversation=False)


async def end_session(
    service: "TerrariumService", session_id: str
) -> list[dict[str, str]]:
    """Explicitly end a conversation and remove its runtime; returns as a stop does."""
    return await _stop_session(service, session_id, end_conversation=True)


def end_absent_part(
    service: "TerrariumService", session_id: str
) -> list[dict[str, str]]:
    """End a session of a machine that is away, without the rest of its team.

    Returns as a stop does, and nothing where the session is not on such a machine.
    """
    if not isinstance(service, MultiNodeTerrariumService):
        return []
    absent = absent_sessions(service, {session_id})
    return _stop.stop_absent(service, absent, meta_for(service), end_conversation=True)


def keep_session(service: "TerrariumService", session_id: str) -> bool:
    """Take back that a session stops or ends once its machine is back."""
    if not isinstance(service, MultiNodeTerrariumService):
        return False
    return keep_running(service, session_id)


async def _stop_session(
    service, session_id: str, *, end_conversation: bool
) -> list[dict[str, str]]:
    """Stop a session with its team; what of it is just being resumed gives way."""
    how = "ended" if end_conversation else "stopped"
    files = _files_elsewhere(service, session_id)
    async with one_end(*files, how=how) as gave_way:
        try:
            return await _stop_now(
                service, session_id, end_conversation=end_conversation
            )
        except KeyError:
            if not gave_way:
                raise
            # Nothing of it ran yet.
            await asyncio.to_thread(leave_closed, files, ended=end_conversation)
            returns = record_of(service).returns
            returns.settle_graphs({normalize_session_stem(path) for path in files})
            return []


def _missed_graph(service, creature_id: str) -> str:
    """The session that is to bring a creature back, empty when none is."""
    if not isinstance(service, MultiNodeTerrariumService):
        return ""
    return record_of(service).returns.graph_of(creature_id)


def _files_elsewhere(service, session_id: str) -> list[Path]:
    """The files here of the session and its team, but for those that run here."""
    if not isinstance(service, MultiNodeTerrariumService):
        return []
    team = record_of(service).team_of(service, session_id)
    return [
        service.mirror.path_of(one)
        for one in sorted(team)
        if not is_session_here(service, one)
    ]


def _being_resumed(service, session_id: str) -> list[Path]:
    """The files of the session and its team that a machine is just getting."""
    if not isinstance(service, MultiNodeTerrariumService):
        return []
    team = record_of(service).team_of(service, session_id)
    return [
        service.mirror.path_of(one) for one in team if is_being_resumed(service, one)
    ]


async def _stop_now(
    service, session_id: str, *, end_conversation: bool
) -> list[dict[str, str]]:
    await learn_start(service, session_id)
    team = session_scope(service, session_id)
    if runs_here(service) and not (
        _is_partly_away(service, session_id)
        or any((meta_for(service).get(one) or {}).get("on_node") for one in team)
    ):
        teams = getattr(service, "saved_teams", None)
        if teams is not None:
            await teams.settled()
        for one in sorted(team):
            await ask_here(
                service,
                "sessions.stop",
                session_id=one,
                end_conversation=end_conversation,
            )
        if teams is not None:
            teams.stopped(team)
        if len(team) > 1:
            forget_graphs(service, team)
        return []
    return await _stop.stop_session(
        service,
        session_id,
        meta=meta_for(service),
        mirror_dir=mirror_dir(service),
        end_conversation=end_conversation,
    )


def _is_partly_away(service, session_id: str) -> bool:
    """Whether a part of the session's team is on a machine that is away, or on one that
    was started again and does not run it yet."""
    if not isinstance(service, MultiNodeTerrariumService):
        return False
    record = record_of(service)
    team = record.team_of(service, session_id)
    awaited = {graph_id for _node, graph_id in record.awaited}
    return bool(absent_sessions(service, team)) or not team.isdisjoint(awaited)


async def apply_recipe_to_session(
    service: "TerrariumService",
    session_id: str,
    *,
    config_path: str,
    watched: bool = False,
) -> list[str]:
    """Add a recipe's channels and creatures to a session; returns the new ids.

    ``watched`` as in :func:`add_creature`.
    Sessions on other machines take no recipe.
    """
    session_id = cluster_fold.home_member(service, session_id)
    if is_session_here(service, session_id):
        return await ask_here(
            service,
            "sessions.apply_recipe",
            session_id=session_id,
            config_path=config_path,
            apart=ids_taken(service),
            watched=watched,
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
    sent: str = "",
) -> str:
    """Hot-plug a creature into an existing session.  Returns creature_id.

    The creature runs in the session's working folder, is bound to the
    session's store and wired onto its ``listen_channels`` /
    ``send_channels`` (which must exist) before it starts, so every event
    persists and resume keeps it; any failure removes it again.

    For a session that lives on a worker the spawn routes through
    ``service.add_creature(..., on_node=<worker>)``. Only a
    path-form config crosses the wire; inline config data or channel
    wiring in the config raise ``InvalidRequestError``.

    The creature joins the session's member group, so it stays in the
    session until removed. ``is_privileged`` None makes it privileged, as any
    creature the user adds. ``sent`` as in :func:`start_creature`. A team gets it at
    its :func:`cluster_fold.home_member`.
    """
    session_id = cluster_fold.home_member(service, session_id)
    if is_session_here(service, session_id):
        if directory_of(service) is not None:
            config = stringify_paths(asdict(config))
        with cut_off_told(service, "_host", joins=True, asked=False):
            return await ask_here(
                service,
                "sessions.add_creature",
                session_id=session_id,
                config=config,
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
    on_node = meta["on_node"]
    defaults = gate_defaults() if watched else {}
    with cut_off_told(service, on_node, joins=True, asked=False):
        info = await service.add_creature(
            data["base_config"],
            graph_id=session_id,
            on_node=on_node,
            name=config.name,
            is_privileged=is_privileged,
            start=start,
            pwd=session_pwd(service, session_id),
            enroll=True,
            defaults=defaults,
            deployed=sent,
        )
    if defaults and not info.prepared:
        await _start_added(
            service,
            info.creature_id,
            defaults,
            on_node,
            start=start,
            joins=True,
        )
    return info.creature_id


def list_creatures(service: "TerrariumService", session_id: str) -> list[dict]:
    """List every creature currently in a session.

    Each entry is annotated with ``home_node`` so the frontend can
    show a site chip without cross-referencing the runtime graph.

    The creatures of a session on this computer are read off its engine.
    For one on a worker they are what it told last.
    """
    if is_session_here(service, session_id):
        return creatures_here(service, [session_id])

    # Remote-spawn metadata supplies the listing when no local graph exists.
    meta = meta_for(service).get(session_id)
    if meta is not None and meta.get("on_node"):
        if remote_meta.is_missing(service, session_id, meta):
            raise remote_meta.missing_error(service, session_id, meta)
        return cluster_fold.worker_creatures(service, session_id, meta)
    raise KeyError(f"session {session_id!r} not found")


async def remove_creature(
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    *,
    subtree: bool = False,
) -> list[dict[str, str]] | None:
    """Remove a creature from a running session; None when it is not in there.

    The creatures it spawned stay and go to its own creator; ``subtree=True``
    removes them as well. Both holds for those on other machines too. Returns the
    ``name`` and ``machine`` of those that go only when their machine is back.
    """
    if isinstance(service, MultiNodeTerrariumService):
        if unheard_creature(service, creature_id, session_id) is not None:
            return await service.remove_creature(creature_id, subtree=subtree)
    team = session_scope(service, session_id)
    is_here = is_session_here(service, session_id)
    on_host = session_of_creature(service, creature_id) in team
    if not on_host:
        if is_here and team == {session_id}:
            return None
        meta = meta_for(service).get(session_id)
        if not is_here and (meta is None or not meta.get("on_node")):
            raise KeyError(f"session {session_id!r} not found")
    try:
        if not on_host:
            creature = await service.get_creature_info(creature_id)
            if creature is None or creature.graph_id not in team:
                return None
        return await service.remove_creature(creature_id, subtree=subtree)
    except KeyError:
        return None


def successor_of(service: "TerrariumService", session_id: str) -> str | None:
    """The running session that one which a merge ended is part of now."""
    return successor_here(service, session_id) or successor(
        record_of(service).went_on, session_id
    )


async def find_session_for_creature(
    service: "TerrariumService", creature_id: str
) -> str | None:
    """Look up the session_id (graph_id) hosting a creature.

    Routes through the :class:`TerrariumService` Protocol — NOT a local
    engine reach-in — so a creature living on a worker node resolves
    just like a host-local one. ``as_engine(service)`` would only ever
    see the host's own engine and 404 every remote creature. A session that a merge
    or a split on its worker began is known here afterwards.
    """
    info = await service.get_creature_info(creature_id)
    if info is None:
        return None
    if info.graph_id not in meta_for(service):
        node = getattr(service, "home_of", lambda _id: None)(creature_id)
        if node in getattr(service, "connected_nodes", tuple)():
            await follow_sessions(service, nodes={node})
    return info.graph_id
