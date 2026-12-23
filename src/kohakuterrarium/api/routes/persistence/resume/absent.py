"""The members of a saved team whose machine is away while the others resume.

They stay in the team, and are resumed on their machine once it is back. So is a
member that ended with the process of its machine while its team runs on.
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
from kohakuterrarium.studio.persistence.store import resolve_session_path_in
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions.cluster.fold import absent_members
from kohakuterrarium.studio.sessions.cluster.members import saved_creatures
from kohakuterrarium.terrarium.multi_node.absent import expect_back
from kohakuterrarium.terrarium.multi_node.group.settle import join_channels
from kohakuterrarium.terrarium.multi_node.record import HOST_NODE, record_of
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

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


def rejoins_teams(function: Rejoin) -> Rejoin:
    """Register what brings the session of a file back to its team."""
    _rejoin[:] = [function]
    return function


def know_folders(service: Any, folders: Callable[[], WorkFolders]) -> None:
    """Members that come back by themselves work in these folders."""
    _folders[service] = folders


async def bring_back(service: Any, path: Path) -> None:
    """Resume the session of a file with its team; one without a team stays as it is.

    A failure is logged: the user can still resume it.
    """
    if not _rejoin or service not in _folders:
        return
    try:
        await _rejoin[0](service, path, await asyncio.to_thread(_folders[service]))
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
            if place in record.awaited and record.team_of(service, place[1]) & running:
                await bring_back(service, service.mirror.path_of(place[1]))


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
    return absent_members(service, session_id)


__all__ = [
    "bring_back",
    "bring_members_back",
    "by_presence",
    "expect_members",
    "know_folders",
    "one_team_at_a_time",
    "rejoins_teams",
]
