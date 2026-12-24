"""The members of a saved team whose machine is away while the others resume.

They stay in the team, and are resumed on their machine once it is back. So is a
member that ended with the process of its machine while its team runs on, and every
session that ran on a machine which went down together with this host.
"""

import asyncio
from collections.abc import Awaitable, Callable, Collection, Mapping
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

from fastapi import HTTPException

from kohakuterrarium.api.routes.persistence.resume.cluster import ClusterMember
from kohakuterrarium.api.work_folders import WorkFolders
from kohakuterrarium.errors import error_text
from kohakuterrarium.session.files import same_session
from kohakuterrarium.session.machines import TEAM_KEY
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.persistence.store import resolve_session_path_in
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions.cluster.fold import absent_members
from kohakuterrarium.studio.sessions.cluster.members import saved_creatures
from kohakuterrarium.terrarium.multi_node.absent import expect_back, not_removed
from kohakuterrarium.terrarium.multi_node.group.settle import join_channels
from kohakuterrarium.terrarium.multi_node.record import HOST_NODE, record_of
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# In the metadata of a saved session: False once its conversation was ended.
OPEN_KEY = "conversation_open"

# Resumes the session of a file with those of its team that run or can.
Rejoin = Callable[[Any, Path, WorkFolders], Awaitable[None]]

_rejoin: list[Rejoin] = []
# Service -> the folders its account may work in now (requires blocking).
_folders: WeakKeyDictionary[Any, Callable[[], WorkFolders]] = WeakKeyDictionary()
_locks: WeakKeyDictionary[Any, asyncio.Lock] = WeakKeyDictionary()


def one_team_at_a_time(service: Any) -> asyncio.Lock:
    """Held while a team of ``service`` is resumed."""
    return _locks.setdefault(service, asyncio.Lock())


def by_presence(
    team: Collection[ClusterMember],
    saved: Collection[ClusterMember] | None,
    *,
    running: Mapping[str, tuple[str, str]],
    connected: Collection[str],
    chosen: str | None = None,
) -> tuple[list[ClusterMember], list[ClusterMember]]:
    """The members that run or can resume, each with its machine, and the others.

    A machine that somebody named, as ``chosen`` for the first session or instead of
    the saved one, has to be there (404).
    """
    homes = {one.sid: one.on_node for one in saved or () if one.on_node != chosen}
    there, absent = [], []
    for one in team:
        if one.sid in running:
            one = one.model_copy(update={"on_node": running[one.sid][1]})
        if one.on_node in connected:
            there.append(one)
        elif homes.get(one.sid) == one.on_node:
            absent.append(one)
        else:
            raise HTTPException(
                status_code=404,
                detail=f"on_node={one.on_node!r} is not a connected lab node",
            )
    return there, absent


def _is_to_stop(service: Any, path: Path) -> bool:
    """Whether the session of a file is noted to stop once its machine is back."""
    graph_id = normalize_session_stem(path)
    return bool(record_of(service).removed_creatures.session_stops([graph_id]))


async def _has_ended(path: Path) -> bool:
    meta = await asyncio.to_thread(read_session_meta, path, keys=(OPEN_KEY,))
    return not meta.get(OPEN_KEY, True)


async def stays_away(service: Any, path: Path, node: str) -> bool:
    """Whether a session does not come back by itself: it was ended or stopped, or all
    its creatures removed, while ``node`` was away.
    """
    # A note is dropped after the file is marked: so it is asked for first.
    if _is_to_stop(service, path) or await _has_ended(path):
        return True
    graph_id = normalize_session_stem(path)
    creatures = await asyncio.to_thread(saved_creatures, path, graph_id)
    return bool(creatures) and not not_removed(service, graph_id, creatures, node)


async def who_returns(
    service: Any,
    there: Collection[ClusterMember],
    absent: Collection[ClusterMember],
    running: Collection[str],
    find: Callable[[ClusterMember], Path | None],
) -> tuple[list[ClusterMember], list[ClusterMember]]:
    """The members, there and absent, of a team that comes back by itself."""
    returning, expected = [], []
    for one in there:
        path = await asyncio.to_thread(find, one)
        gone = path is not None and await stays_away(service, path, one.on_node)
        if one.sid in running or not gone:
            returning.append(one)
    for one in absent:
        path = await asyncio.to_thread(find, one)
        if path is None or _is_to_stop(service, path) or not await _has_ended(path):
            expected.append(one)
    return returning, expected


async def without_ended(
    there: Collection[ClusterMember],
    running: Collection[str],
    asked: Path,
    find: Callable[[ClusterMember], Path | None],
) -> list[ClusterMember]:
    """Those of a running team to resume when the session of ``asked`` is opened.

    A member that was ended comes back only when it is asked for itself.
    """
    left = []
    for one in there:
        path = await asyncio.to_thread(find, one)
        own = path is None or same_session(path, asked)
        if own or one.sid in running or not await _has_ended(path):
            left.append(one)
    return left


def rejoins_teams(function: Rejoin) -> Rejoin:
    """Register what brings the session of a file back to its team."""
    _rejoin[:] = [function]
    return function


def know_folders(service: Any, folders: Callable[[], WorkFolders]) -> None:
    """Members that come back by themselves work in these folders."""
    _folders[service] = folders


def folders_of(service: Any) -> WorkFolders:
    """The folders that the account of ``service`` may work in now (requires blocking)."""
    return _folders[service]()


async def bring_back(service: Any, path: Path) -> None:
    """Resume the session of a file with its team, or alone if it is to come back so.

    A failure is logged: the user can still resume it.
    """
    if not _rejoin or service not in _folders:
        return
    try:
        await _rejoin[0](service, path, await asyncio.to_thread(folders_of, service))
    except Exception as exc:  # noqa: BLE001 - a background step ends here
        logger.warning(
            "a session did not come back to its team",
            path=str(path),
            error=error_text(exc),
        )


async def bring_members_back(service: Any, node: str) -> None:
    """Resume on a machine that is back what the running teams miss of it.

    Who is still missing is tried again once another member came back or was deleted.
    """
    record = record_of(service)
    before: set[tuple[str, str]] = set()
    while (missing := {one for one in record.awaited if one[0] == node}) != before:
        before = missing
        for place in missing:
            running = graph_homes(service).keys()
            team = record.team_of(service, place[1])
            path = service.mirror.path_of(place[1])
            if place not in record.awaited or not team & running:
                continue
            if not await stays_away(service, path, node):
                await bring_back(service, path)


async def _comes_by_itself(service: Any, node: str, graph_id: str) -> bool:
    """Whether a session is still to come back on ``node``, and not with this computer's."""
    mirror = service.mirror
    if graph_id in graph_homes(service) or mirror.owner_of(graph_id) != node:
        return False
    path = mirror.path_of(graph_id)
    try:
        meta = await asyncio.to_thread(read_session_meta, path, keys=(TEAM_KEY,))
        if any(one.get("on_node") == HOST_NODE for one in meta.get(TEAM_KEY) or ()):
            return False
        return not await stays_away(service, path, node)
    except Exception as exc:  # noqa: BLE001 - one file must not hold up the others
        logger.warning("a session stays cut off", path=str(path), error=str(exc))
        return False


async def bring_sessions_back(service: Any, node: str) -> None:
    """Resume on a machine what ended with its last process while this host was down.

    A team with a session of this computer comes back with that one. What fails is
    ``cut off`` and can be resumed by hand; what a new connection interrupts waits.
    """
    record = record_of(service)
    for place in {one for one in record.cut_off if one[0] == node}:
        if await _comes_by_itself(service, *place):
            record.coming.add(place)
    for place in sorted(one for one in record.coming if one[0] == node):
        if await _comes_by_itself(service, *place):
            await bring_back(service, service.mirror.path_of(place[1]))
        if node in service.connected_nodes():
            record.coming.discard(place)
            record.cut_off.discard(place)


async def expect_members(
    service: Any,
    session_id: str,
    absent: Collection[ClusterMember],
    session_dir: Path,
) -> list[dict[str, Any]]:
    """Keep ``absent`` in the team of a running session; the creatures it misses."""
    beside = (graph_homes(service).get(session_id, HOST_NODE), session_id)
    graphs = {session_id}
    for member in absent:
        path = await asyncio.to_thread(
            resolve_session_path_in, member.file or member.sid, session_dir
        )
        if path is None:
            continue
        graph_id = normalize_session_stem(path)
        creatures = await asyncio.to_thread(saved_creatures, path, graph_id)
        if expect_back(service, graph_id, creatures, member.on_node, beside):
            graphs.add(graph_id)
    if len(graphs) > 1:
        await join_channels(service, record_of(service).team_of(service, session_id))
        # Its creatures learn whom they work with from the next list.
        await service.list_creatures()
    return absent_members(service, session_id)


__all__ = [
    "bring_back",
    "bring_members_back",
    "bring_sessions_back",
    "by_presence",
    "expect_members",
    "know_folders",
    "one_team_at_a_time",
    "rejoins_teams",
    "stays_away",
    "who_returns",
    "without_ended",
]
