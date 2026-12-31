"""Fold multi-node cluster members into unified Studio sessions.

Cross-node links represent one logical graph, so listings use the lexicographically
smallest session ID and Session handles expose creatures from every member. The
helpers transform service link state and caller-provided metadata without owning
session lifecycle state.
"""

from collections.abc import Collection, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.llm.profiles.access import normalize_capabilities
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.sessions.here import creatures_here, is_session_here
from kohakuterrarium.studio.sessions.cluster.members import saved_id, saved_member
from kohakuterrarium.studio.sessions.handles import SessionListing
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.studio.sessions.remote_meta import is_missing, own_name
from kohakuterrarium.terrarium.multi_node.away.absent import absent_rows, known_row
from kohakuterrarium.terrarium.multi_node.cluster import cluster_groups, groups_of
from kohakuterrarium.terrarium.multi_node.names import graph_homes
from kohakuterrarium.terrarium.multi_node.record import HOST_NODE, record_of
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium import TerrariumService

logger = get_logger(__name__)


# Re-export the terrarium-tier grouping helper for existing Studio callers without
# reintroducing a terrarium-to-Studio dependency.


def sid_to_primary(service: "TerrariumService") -> dict[str, str]:
    """Map every cluster member sid → its primary (lex-smallest) sid."""
    return _primaries(cluster_groups(service))


def _primaries(groups: Mapping[str, Collection[str]]) -> dict[str, str]:
    return {sid: primary for primary, members in groups.items() for sid in members}


def _is_there(service: "TerrariumService", session_id: str) -> bool:
    """Whether a part of a team runs on a machine that can be asked."""
    if is_session_here(service, session_id):
        return True
    meta = meta_for(service).get(session_id) or {}
    if not meta.get("on_node") or is_missing(service, session_id, meta):
        return False
    return (meta["on_node"], session_id) not in record_of(service).awaited


def home_member(service: "TerrariumService", session_id: str) -> str:
    """The session whose machine and folder are those of the team ``session_id`` leads.

    That is the part on this computer, else the one that began first of those that
    run; ``session_id`` itself for a session without a team.
    """
    members = sorted(cluster_groups(service).get(session_id, ()))
    here = next((sid for sid in members if is_session_here(service, sid)), None)
    if here is not None:
        return here
    known = meta_for(service)
    there = [sid for sid in members if _is_there(service, sid)]
    began = {sid: str((known.get(sid) or {}).get("created_at") or "~") for sid in there}
    return min(there, key=lambda sid: (began[sid], sid), default=session_id)


def naming_member(service: "TerrariumService", session_id: str) -> str:
    """The part of the team ``session_id`` leads that says what the team is called.

    Its first, or while that does not run :func:`home_member`.
    """
    if _is_there(service, session_id):
        return session_id
    return home_member(service, session_id)


def _not_entered(
    service: "TerrariumService", members: Collection[str]
) -> dict[str, list[dict[str, Any]]]:
    """The creatures of the parts of a team that another machine says it runs and that
    have no metadata here yet, by part.

    A resume, or a machine that joined, enters a part some steps after it was listed.
    """
    if not (missing := set(members) - meta_for(service).keys()):
        return {}
    homes, listed = graph_homes(service), record_of(service).creatures
    return {
        sid: [
            known_row(info, homes[sid])
            for info in listed.get(homes[sid], ())
            if info.graph_id == sid
        ]
        for sid in missing
        if homes.get(sid, HOST_NODE) != HOST_NODE
    }


def fold_session_listings(
    meta_listings: list[SessionListing], service: "TerrariumService"
) -> list[SessionListing]:
    """Fold per-meta listings into one entry per cluster.

    For each of :func:`cluster_groups`: one listing under the primary
    (lex-smallest) sid, also while the machine of that one is away, with the
    name of :func:`naming_member` and the summed ``creatures`` counts of the
    members. Its ``node_id`` is that of :func:`home_member`; cluster members
    keep their distinct ``home_node`` per-creature in the folded
    :func:`fold_session_creatures` view, not here.

    Listings whose sid is not part of any cluster pass through
    unchanged.
    """
    groups = cluster_groups(service)
    mapping = _primaries(groups)
    if not mapping:
        return meta_listings
    members: dict[str, SessionListing] = {}
    primary_counts: dict[str, int] = {}
    passthrough: list[SessionListing] = []
    for listing in meta_listings:
        primary = mapping.get(listing.session_id)
        if primary is None:
            passthrough.append(listing)
            continue
        primary_counts[primary] = primary_counts.get(primary, 0) + listing.creatures
        members[listing.session_id] = listing
    folded: list[SessionListing] = []
    for primary, count in primary_counts.items():
        entering = _not_entered(service, groups[primary] - members.keys())
        count += sum(len(rows) for rows in entering.values())
        there = next(one for sid, one in members.items() if mapping[sid] == primary)
        named = members.get(naming_member(service, primary), there)
        folded.append(
            SessionListing(
                session_id=primary,
                name=named.name,
                running=named.running,
                creatures=count,
                node_id=members.get(home_member(service, primary), named).node_id,
            )
        )
    return passthrough + folded


def worker_creatures(
    service: "TerrariumService", session_id: str, meta: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """The status of the creatures of a session on a worker, as it told last.

    The one ``meta`` names comes first and with the model chosen for it here, also
    while the worker has told nothing yet.
    """
    node = meta.get("on_node") or "_host"
    lead = meta.get("creature_id") or session_id
    rows = {
        info.creature_id: known_row(info, node)
        for info in record_of(service).creatures.get(node, ())
        if info.graph_id == session_id
    }
    first = {
        **rows.pop(lead, {}),
        "creature_id": lead,
        "agent_id": lead,
        "name": own_name(meta),
        "graph_id": session_id,
        "home_node": node,
        "running": bool(meta.get("running", True)),
        "is_privileged": bool(meta.get("is_privileged", False)),
        "model": str(meta.get("model") or ""),
        "llm_name": str(meta.get("llm_name") or ""),
        "token_usage": dict(meta.get("token_usage") or {}),
        "context_tokens": int(meta.get("context_tokens") or 0),
        "capabilities": normalize_capabilities(meta.get("capabilities")),
    }
    return [first, *rows.values()]


def fold_session_creatures(
    service: "TerrariumService",
    primary_sid: str,
    meta_registry: dict[str, dict[str, Any]],
) -> list[dict] | None:
    """The creatures of every member of a cluster, each with its ``home_node``.

    ``None`` when ``primary_sid`` is not the primary of a cluster. Those of this
    computer come first; members on workers that are away, or do not run them again
    yet, are left out: :func:`absent_members` has those.
    """
    members = cluster_groups(service).get(primary_sid)
    if not members or len(members) < 2:
        return None
    creatures = creatures_here(service, sorted(members))
    seen = {creature["creature_id"] for creature in creatures}
    entering = _not_entered(service, members)
    for sid in sorted(members):
        meta = meta_registry.get(sid)
        if meta is None:
            rows = entering.get(sid, [])
        elif meta.get("on_node") and _is_there(service, sid):
            rows = worker_creatures(service, sid, meta)
        else:
            continue
        for creature in rows:
            if creature["creature_id"] not in seen:
                seen.add(creature["creature_id"])
                creatures.append(creature)
    return creatures or None


def absent_members(service: "TerrariumService", session_id: str) -> list[dict]:
    """The creatures that a session, or its team, misses."""
    if not isinstance(service, MultiNodeTerrariumService):
        return []
    team = record_of(service).team_of(service, session_id)
    return absent_rows(service, team)


def persist_cluster_members_to_mirror(
    service: "TerrariumService",
    session_id: str,
    mirror_dir: Path,
    saved_paths: Mapping[str, Path] | None = None,
    stores: Mapping[str, SessionStore] | None = None,
) -> None:
    """Persist cluster membership into each host-side mirror store.

    ``service._cluster_links`` lives only on the live
    ``MultiNodeTerrariumService`` instance — host restart wipes it,
    and ``stop_session`` (the typical caller) drops the engine graph
    and studio ``_meta`` entry. Without persistence, a subsequent
    resume can never know the closed session was part of a cluster
    and silently downgrades it to a singleton.

    Members whose machine is away stay in the team. Snapshot the
    cluster's ``(node, sid)`` pairs into each member's
    host-side mirror :class:`SessionStore` meta under the
    ``cluster_members`` key. The persistence resume route reads this
    on resume to drive a multi-worker push. ``saved_paths`` gives the file
    of each member that was resumed from one; membership names those sessions.
    ``stores`` are the open files of the members that run on this computer.

    Best-effort: any exception is swallowed (logged at debug) so a
    persistence failure cannot wedge ``stop_session``. The mirror
    writer holds the file in WAL mode; a short-lived second
    connection from here commits cleanly.
    """
    record = record_of(service)
    links = {*(getattr(service, "_cluster_links", None) or ()), *record.links}
    team = next((g for g in groups_of(links).values() if session_id in g), set())
    members = {gid: node for link in links for node, gid in link if gid in team}
    if len(members) < 2:
        return
    stores = stores or {}
    here = {sid: Path(store.path) for sid, store in stores.items()}
    resumed = {
        sid: path
        for sid, path in {**(saved_paths or {}), **here}.items()
        if sid in members and path.exists()
    }
    files = {
        sid: resumed.get(sid) or current_file(mirror_dir / f"{sid}.kohakutr")
        for sid in sorted(members)
    }
    payload = [
        saved_member(
            saved_id(resumed[sid]) if sid in resumed else sid, members[sid], path
        )
        for sid, path in files.items()
    ]
    member_paths = [(sid, path) for sid, path in files.items() if path.exists()]
    canonical_conversation_id = ""
    for sid, path in member_paths:
        try:
            with _opened(path, stores.get(sid)) as primary_store:
                canonical_conversation_id = str(
                    primary_store.ensure_conversation_id() or ""
                )
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning(
                "CF-6: failed to read cluster conversation identity",
                path=str(path),
                error=str(exc),
                exc_info=True,
            )
        if canonical_conversation_id:
            break

    for sid, path in member_paths:
        try:
            with _opened(path, stores.get(sid)) as member_store:
                member_store.meta["cluster_members"] = payload
                if canonical_conversation_id:
                    member_store.meta["conversation_id"] = canonical_conversation_id
                if hasattr(member_store, "checkpoint"):
                    member_store.checkpoint()
        except Exception as e:  # pragma: no cover - defensive
            logger.warning(
                "CF-6: failed to persist cluster_members",
                session_id=sid,
                error=str(e),
                exc_info=True,
            )


@contextmanager
def _opened(path: Path, store: SessionStore | None) -> Iterator[SessionStore]:
    """The open ``store`` of a file, or one that is open for this block only."""
    if store is not None:
        yield store
        return
    opened = SessionStore(path)
    try:
        yield opened
    finally:
        opened.close(update_status=False)


__all__ = [
    "absent_members",
    "cluster_groups",
    "fold_session_creatures",
    "fold_session_listings",
    "home_member",
    "naming_member",
    "persist_cluster_members_to_mirror",
    "sid_to_primary",
    "worker_creatures",
]
