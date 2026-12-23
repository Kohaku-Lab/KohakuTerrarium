"""Fold multi-node cluster members into unified Studio sessions.

Cross-node links represent one logical graph, so listings use the lexicographically
smallest session ID and Session handles expose creatures from every member. The
helpers transform service link state and caller-provided metadata without owning
session lifecycle state.
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.external.access import normalize_capabilities
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.resume.target import current_file
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.sessions.here import creatures_here
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions.cluster.members import saved_member
from kohakuterrarium.studio.sessions.handles import SessionListing
from kohakuterrarium.studio.sessions.remote_meta import is_away, own_name
from kohakuterrarium.terrarium.multi_node.cluster import cluster_groups
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium import TerrariumService

logger = get_logger(__name__)


# Re-export the terrarium-tier grouping helper for existing Studio callers without
# reintroducing a terrarium-to-Studio dependency.


def sid_to_primary(service: "TerrariumService") -> dict[str, str]:
    """Map every cluster member sid → its primary (lex-smallest) sid."""
    mapping: dict[str, str] = {}
    for primary, members in cluster_groups(service).items():
        for sid in members:
            mapping[sid] = primary
    return mapping


def fold_session_listings(
    meta_listings: list[SessionListing], service: "TerrariumService"
) -> list[SessionListing]:
    """Fold per-meta listings into one entry per cluster.

    For each cluster recorded in ``service._cluster_links``: keep the
    primary (lex-smallest sid) listing, drop the non-primary listings,
    and sum the per-member ``creatures`` counts onto the primary. The
    primary's ``node_id`` is preserved (home of the primary creature) —
    cluster members keep their distinct ``home_node`` per-creature in
    the folded :func:`fold_session_creatures` view, not here.

    Listings whose sid is not part of any cluster pass through
    unchanged.
    """
    mapping = sid_to_primary(service)
    if not mapping:
        return meta_listings
    primaries: dict[str, SessionListing] = {}
    primary_counts: dict[str, int] = {}
    passthrough: list[SessionListing] = []
    for listing in meta_listings:
        primary = mapping.get(listing.session_id)
        if primary is None:
            passthrough.append(listing)
            continue
        primary_counts[primary] = primary_counts.get(primary, 0) + listing.creatures
        if listing.session_id == primary:
            primaries[primary] = listing
    folded: list[SessionListing] = []
    for primary, count in primary_counts.items():
        proto = primaries.get(primary)
        if proto is None:
            # A missing primary leaves no authoritative name or home node to render.
            continue
        folded.append(
            SessionListing(
                session_id=proto.session_id,
                name=proto.name,
                running=proto.running,
                creatures=count,
                node_id=proto.node_id,
            )
        )
    return passthrough + folded


def fold_session_creatures(
    service: "TerrariumService",
    primary_sid: str,
    meta_registry: dict[str, dict[str, Any]],
    *,
    live_creatures: list[dict] | None = None,
) -> list[dict] | None:
    """For a primary cluster sid, gather creatures from every member.

    Returns ``None`` if ``primary_sid`` is not the primary of any
    cluster recorded in ``service._cluster_links``. Otherwise walks the
    cluster's member sids (sorted, primary first) and unions each
    member's ``_meta`` creature info, and what the engine of this computer
    says of its own members; ``home_node`` is preserved per-
    creature so the frontend renders the correct site chip for each.

    ``meta_registry`` is the lifecycle module's ``_meta`` dict — passed
    in rather than imported to keep this module side-effect-free.

    CF-12: ``live_creatures`` is an optional list of per-creature dicts
    (as returned by ``service.list_creatures`` fan-out) that takes
    precedence over ``_meta`` lookups. Newly spawned cluster peers may
    not yet have their ``_meta`` row populated by the host's lifecycle
    layer, so reading ``_meta`` alone misses them; folding the live
    roster ensures every reachable creature surfaces immediately.
    """
    groups = cluster_groups(service)
    members = groups.get(primary_sid)
    if not members or len(members) < 2:
        return None
    creatures: list[dict] = []
    seen: set[str] = set()
    # Live worker data takes precedence over the host's eventually consistent cache.
    if live_creatures:
        for entry in live_creatures:
            cid = entry.get("creature_id") or entry.get("agent_id")
            if not cid or cid in seen:
                continue
            seen.add(cid)
            creatures.append(
                {
                    "creature_id": cid,
                    "agent_id": cid,
                    "name": entry.get("name", ""),
                    "home_node": entry.get("home_node", "_host") or "_host",
                    "running": bool(entry.get("running", True)),
                    "is_privileged": bool(entry.get("is_privileged", False)),
                    "model": str(entry.get("model", "") or ""),
                    "llm_name": str(entry.get("llm_name", "") or ""),
                    "token_usage": dict(entry.get("token_usage") or {}),
                    "context_tokens": int(entry.get("context_tokens", 0) or 0),
                    "capabilities": normalize_capabilities(entry.get("capabilities")),
                }
            )
    for creature in creatures_here(service, sorted(members)):
        if creature["creature_id"] not in seen:
            seen.add(creature["creature_id"])
            creatures.append(creature)
    for sid in sorted(members):
        meta = meta_registry.get(sid)
        if meta is None or not meta.get("on_node") or is_away(service, meta):
            continue
        cid = meta.get("creature_id") or sid
        if cid in seen:
            continue
        seen.add(cid)
        creatures.append(
            {
                "creature_id": cid,
                "agent_id": cid,
                "name": own_name(meta),
                "home_node": meta.get("on_node", "_host") or "_host",
                "running": bool(meta.get("running", True)),
                "is_privileged": bool(meta.get("is_privileged", False)),
                # B3/B4: surface the cached model + llm_name so the
                # ModelSwitcher renders the chip without a follow-up
                # status fetch on every cluster-member entry.
                "model": str(meta.get("model", "") or ""),
                "llm_name": str(meta.get("llm_name", "") or ""),
                "token_usage": dict(meta.get("token_usage") or {}),
                "context_tokens": int(meta.get("context_tokens", 0) or 0),
                "capabilities": normalize_capabilities(meta.get("capabilities")),
            }
        )
    return creatures or None


async def refresh_cluster_creatures_live(
    service: "TerrariumService", session_id: str
) -> list[dict] | None:
    """Pull a live cluster roster through ``service.list_creatures()``.

    Returns a list of per-creature dicts (in the shape that
    :func:`fold_session_creatures` accepts as ``live_creatures``) for
    every creature whose ``graph_id`` belongs to the cluster keyed by
    ``session_id``'s primary sid. ``None`` is returned when
    ``session_id`` is not part of any recorded cluster — callers fall
    through to the ``_meta``-only fold.

    This decouples ``get_session_async`` from the live-refresh logic
    (keeps lifecycle.py under the 1000-line hard cap) and lets unit
    tests probe the live-fold path directly.
    """
    primary_id = sid_to_primary(service).get(session_id, session_id)
    member_sids = cluster_groups(service).get(primary_id, set())
    if not member_sids or len(member_sids) < 2:
        return None
    try:
        live_infos = await service.list_creatures()
    except Exception:  # pragma: no cover - best-effort live refresh
        return None
    live_for_cluster: list[dict] = []
    for info in live_infos or ():
        graph_id = getattr(info, "graph_id", None) or (
            info.get("graph_id") if isinstance(info, dict) else None
        )
        if graph_id not in member_sids:
            continue
        cid = getattr(info, "creature_id", None) or (
            info.get("creature_id") if isinstance(info, dict) else None
        )
        if not cid:
            continue
        home = service.home_of(cid) or "_host"
        live_for_cluster.append(
            {
                "creature_id": cid,
                "agent_id": cid,
                "name": getattr(info, "name", "") or "",
                "home_node": home,
                "running": bool(getattr(info, "is_running", True)),
                "is_privileged": bool(getattr(info, "is_privileged", False)),
                "model": str(getattr(info, "model", "") or ""),
                "llm_name": str(getattr(info, "llm_name", "") or ""),
                "token_usage": dict(getattr(info, "token_usage", None) or {}),
                "context_tokens": int(getattr(info, "context_tokens", 0) or 0),
                "capabilities": normalize_capabilities(
                    getattr(info, "capabilities", None)
                ),
            }
        )
    return live_for_cluster or None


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

    Snapshot the cluster's ``(node, sid)`` pairs into each member's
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
    links = getattr(service, "_cluster_links", None)
    if not links:
        return
    # Traverse linked session pairs to collect the full connected cluster.
    members: dict[str, str] = {}  # Session ID mapped to its home node.
    queue: list[str] = [session_id]
    while queue:
        current = queue.pop()
        for pair in links:
            sids = list(pair)
            if current not in (gid for (_node, gid) in sids):
                continue
            for node, gid in sids:
                if gid not in members:
                    members[gid] = node
                    queue.append(gid)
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
            _saved_id(resumed[sid]) if sid in resumed else sid, members[sid], path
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


def _saved_id(path: Path) -> str:
    """The session id a saved file records, which its file name may not match."""
    recorded = read_session_meta(path).get("session_id")
    return str(recorded or normalize_session_stem(path))


__all__ = [
    "cluster_groups",
    "fold_session_creatures",
    "fold_session_listings",
    "persist_cluster_members_to_mirror",
    "refresh_cluster_creatures_live",
    "sid_to_primary",
]
