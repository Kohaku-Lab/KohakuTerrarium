"""Stop sessions that run on other machines and mark every saved copy of them.

A team can have members on this computer as well; they stop with the others.
"""

import asyncio
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.studio.node.sessions.here import (
    ask_here,
    paths_here,
    sessions_here,
    stores_here,
)
from kohakuterrarium.studio.sessions.cluster import fold as cluster_fold
from kohakuterrarium.studio.sessions.remote_meta import is_away
from kohakuterrarium.studio.sessions.started_elsewhere import stopped_there
from kohakuterrarium.studio.sessions.stop import marks
from kohakuterrarium.terrarium.multi_node.away.stopped_sessions import (
    absent_sessions,
    stop_later,
)
from kohakuterrarium.terrarium.multi_node.channels.replication import forget_graphs
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def persist_cluster_members_to_mirror(
    service,
    session_id: str,
    mirror_dir: Path,
    meta: dict[str, dict[str, Any]],
    stores: Mapping[str, Any] | None = None,
    own_paths: Mapping[str, Path] | None = None,
) -> None:
    """Persist cluster membership before live service links disappear.

    ``own_paths`` are the files of the members on this computer, and ``stores`` those
    of them that this process has open.
    """
    saved_paths = {
        sid: current_file(entry["resumed_from"])
        for sid, entry in meta.items()
        if entry.get("resumed_from") and entry.get("remote_session_path")
    }
    cluster_fold.persist_cluster_members_to_mirror(
        service, session_id, mirror_dir, {**saved_paths, **(own_paths or {})}, stores
    )


async def _update_remote_lifecycle(
    service,
    session_id: str,
    entry: dict[str, Any],
    *,
    end_conversation: bool,
    status_override: str | None = None,
) -> None:
    node_id = str(entry.get("on_node") or "")
    session_path = str(entry.get("remote_session_path") or "")
    host = getattr(service, "_host", None)
    if not node_id or not session_path or host is None:
        if not entry.get("conversation_id"):
            return
        raise RuntimeError(
            f"remote session {session_id!r} has no lifecycle synchronization target"
        )
    response = await host.request(
        to_node=node_id,
        namespace="terrarium.session",
        type="set_lifecycle",
        body={
            "session_path": session_path,
            "conversation_open": not end_conversation,
            "status": status_override
            or ("completed" if end_conversation else "paused"),
        },
        timeout=60.0,
    )
    if not isinstance(response, dict) or response.get("ok") is not True:
        raise RuntimeError(f"remote lifecycle update failed: {response!r}")


async def _update_remote_cluster_lifecycle(
    service,
    session_ids: list[str],
    meta: dict[str, dict[str, Any]],
    *,
    end_conversation: bool,
    status_override: str | None = None,
) -> None:
    updated: list[tuple[str, dict[str, Any]]] = []
    try:
        for member_id in session_ids:
            entry = meta.get(member_id)
            if entry is None:
                raise KeyError(f"cluster member {member_id!r} metadata is missing")
            await _update_remote_lifecycle(
                service,
                member_id,
                entry,
                end_conversation=end_conversation,
                status_override=status_override,
            )
            updated.append((member_id, entry))
    except Exception:
        for member_id, entry in reversed(updated):
            try:
                await _update_remote_lifecycle(
                    service,
                    member_id,
                    entry,
                    end_conversation=False,
                    status_override="running",
                )
            except Exception as rollback_error:
                logger.error(
                    "Failed to roll back remote lifecycle marker",
                    session_id=member_id,
                    error=str(rollback_error),
                    exc_info=True,
                )
        raise


async def _remote_creature_ids(
    service,
    session_ids: list[str],
    meta: dict[str, dict[str, Any]],
) -> list[str]:
    """Resolve every creature in the remote member graphs before teardown."""
    by_session: dict[str, list[str]] = {session_id: [] for session_id in session_ids}
    list_creatures = getattr(service, "list_creatures", None)
    if callable(list_creatures):
        try:
            roster = await list_creatures()
        except Exception as exc:  # noqa: BLE001 - metadata remains a safe fallback
            logger.warning(
                "Failed to enumerate remote session creatures",
                error=str(exc),
                exc_info=True,
            )
            roster = ()
        for info in roster or ():
            graph_id = getattr(info, "graph_id", None) or (
                info.get("graph_id") if isinstance(info, dict) else None
            )
            creature_id = getattr(info, "creature_id", None) or (
                info.get("creature_id") if isinstance(info, dict) else None
            )
            if graph_id in by_session and creature_id:
                by_session[graph_id].append(str(creature_id))

    resolved: list[str] = []
    seen: set[str] = set()
    missing: list[str] = []
    for session_id in session_ids:
        candidates = by_session[session_id]
        entry = meta.get(session_id) or {}
        fallback_ids = entry.get("creature_ids")
        if isinstance(fallback_ids, list):
            candidates.extend(
                str(creature_id)
                for creature_id in fallback_ids
                if isinstance(creature_id, str) and creature_id
            )
        fallback = str(entry.get("creature_id") or "")
        if fallback and fallback not in candidates:
            candidates.append(fallback)
        if not candidates:
            missing.append(session_id)
            continue
        for creature_id in candidates:
            if creature_id in seen:
                continue
            seen.add(creature_id)
            resolved.append(creature_id)
    if missing:
        raise RuntimeError(
            "remote session members have no creature teardown target: "
            + ", ".join(sorted(missing))
        )
    return resolved


async def stop_session(
    service,
    session_id: str,
    *,
    meta: dict[str, dict[str, Any]],
    mirror_dir: Path,
    end_conversation: bool = False,
) -> list[dict[str, str]]:
    """Stop a session that runs on other machines, or end its conversation.

    Members on this computer stop too. Those on a machine that is away stop once it is
    back; the ``name`` and ``machine`` of each are returned.
    """
    teams = getattr(service, "saved_teams", None)
    if teams is not None:
        await teams.settled()
    persist_cluster_members_to_mirror(
        service,
        session_id,
        mirror_dir,
        meta,
        stores_here(service),
        paths_here(service),
    )
    record = record_of(service)
    whole = record.team_of(service, session_id)
    absent = absent_sessions(service, whole)
    team = [
        one
        for one in sorted(whole)
        if one not in absent
        and record.holder(one) is None
        and not is_away(service, meta.get(one) or {})
    ]
    if not team and not absent:
        node = record.holder(session_id) or meta[session_id]["on_node"]
        raise KeyError(f"machine {node!r} is not connected")
    own = sessions_here(service, team)
    entry = meta.get(session_id) or {}
    if session_id not in own and "on_node" not in entry and team == [session_id]:
        meta.pop(session_id, None)
        raise KeyError(f"session {session_id!r} not found")
    how = {"meta": meta, "mirror_dir": mirror_dir, "end_conversation": end_conversation}
    # Parts that did not come back to their machine run nowhere.
    lost = [one for one in team if one not in {*own, *meta}]
    await stop_members(
        service, [one for one in team if one not in {*own, *lost}], own, **how
    )
    if lost:
        await mark_members(service, lost, **how)
        copies = marks.host_copies(lost, meta, mirror_dir)
        await asyncio.to_thread(marks.note_stopped, copies)
        forget_graphs(service, lost)
    if teams is not None:
        teams.stopped(whole)
    logger.info(
        "Session ended" if end_conversation else "Session stopped",
        session_id=session_id,
        waits_for=sorted(set(absent.values())),
    )
    waiting = stop_absent(service, absent, meta, end_conversation=end_conversation)
    if not set(absent.values()).isdisjoint(service.connected_nodes()):
        # A machine that is just back is told once its creatures are listed.
        await service.list_creatures()
    return waiting


def stop_absent(
    service: Any,
    absent: dict[str, str],
    meta: dict[str, dict[str, Any]],
    *,
    end_conversation: bool,
) -> list[dict[str, str]]:
    """Have these sessions stop once their machines are back; returns as a stop does."""
    for graph_id, node in absent.items():
        stop_later(service, graph_id, node, end=end_conversation)
    return [
        {"name": _name_of(service, graph_id, meta), "machine": node}
        for graph_id, node in sorted(absent.items())
    ]


def _name_of(service: Any, session_id: str, meta: dict[str, dict[str, Any]]) -> str:
    record = record_of(service)
    title = record.saved_title(session_id) or (meta.get(session_id) or {}).get("name")
    if title:
        return str(title)
    known = (one for listed in record.creatures.values() for one in listed)
    names = [one.name for one in known if one.graph_id == session_id]
    return ", ".join(names) or session_id


async def stop_members(
    service: Any,
    cluster_session_ids: list[str],
    own: Collection[str] = (),
    *,
    meta: dict[str, dict[str, Any]],
    mirror_dir: Path,
    end_conversation: bool,
) -> None:
    """Stop these sessions of connected machines, and the ``own`` ones of this computer.

    The saved files are marked before the runtime goes: a failed mark leaves the
    sessions running, so the caller can try again.
    """
    targets = _remote_unload_targets(cluster_session_ids, meta)
    await _remote_creature_ids(service, cluster_session_ids, meta)
    await mark_members(
        service,
        cluster_session_ids,
        meta=meta,
        mirror_dir=mirror_dir,
        end_conversation=end_conversation,
    )
    for member_id in own:
        await ask_here(
            service,
            "sessions.stop",
            session_id=member_id,
            end_conversation=end_conversation,
        )
    # A lost reply can mean the worker already unloaded the graph, so a failure
    # keeps the marks until a retry confirms that all members are stopped.
    at_rest = await _unload_remote_sessions(service, targets, meta)
    # No runtime of theirs writes how they ended.
    copies = marks.host_copies(at_rest, meta, mirror_dir)
    await asyncio.to_thread(marks.note_stopped, copies)
    for member_id in cluster_session_ids:
        meta.pop(member_id, None)
    forget_graphs(service, [*cluster_session_ids, *own])


async def mark_members(
    service: Any,
    session_ids: list[str],
    *,
    meta: dict[str, dict[str, Any]],
    mirror_dir: Path,
    end_conversation: bool,
) -> None:
    """Mark the files of these sessions as paused or ended, on their machines and here.

    Of one without ``meta`` only the copy here is known.
    """
    known = [one for one in session_ids if one in meta]
    await _update_remote_cluster_lifecycle(
        service, known, meta, end_conversation=end_conversation
    )
    try:
        marks.mark_copies(
            marks.host_copies(session_ids, meta, mirror_dir),
            marks.stopped_mark(end_conversation=end_conversation),
        )
    except Exception:
        await _update_remote_cluster_lifecycle(
            service,
            known,
            meta,
            end_conversation=False,
            status_override="running",
        )
        raise


def _remote_unload_targets(session_ids, meta) -> list[tuple[str, str, str]]:
    """Validate every member before changing lifecycle markers or sending RPCs."""
    targets = []
    for session_id in session_ids:
        entry = meta.get(session_id)
        if entry is None:
            raise RuntimeError(f"remote session {session_id!r} metadata is missing")
        node = entry.get("on_node")
        if not isinstance(node, str) or not node.strip():
            raise RuntimeError(f"remote session {session_id!r} has no worker node")
        targets.append((session_id, node, entry.get("remote_session_path", "")))
    return targets


async def _unload_remote_sessions(service, targets, meta) -> list[str]:
    """Unload worker graphs through the session adapter, preserving saved state.

    Returns the sessions that ran no more, or had only begun to come back.
    """
    at_rest = []
    for session_id, node, session_path in targets:
        response = await service._host.request(
            to_node=node,
            namespace="terrarium.session",
            type="unload",
            body={
                "graph_id": session_id,
                "session_path": session_path,
            },
            timeout=60.0,
        )
        if not isinstance(response, dict) or response.get("ok") is not True:
            raise RuntimeError(f"remote session unload failed: {response!r}")
        removed = set(response.get("removed", ()))
        if response.get("ran") is False:
            at_rest.append(session_id)
        stopped_there(session_id, meta.get(session_id) or {}, removed)
        home = getattr(service, "_home", {})
        for creature_id in removed:
            home.pop(creature_id, None)
        cache = getattr(service, "_creature_name_cache", {})
        for key, entries in list(cache.items()):
            remaining = {entry for entry in entries if entry[2] not in removed}
            if remaining:
                cache[key] = remaining
            else:
                cache.pop(key, None)
    return at_rest
