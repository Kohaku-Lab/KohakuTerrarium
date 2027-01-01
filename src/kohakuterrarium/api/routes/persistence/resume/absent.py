"""The members of a saved team whose machine is away while the others resume.

They stay in the team, and are resumed on their machine once it is back. So is a
member that ended with the process of its machine while its team runs on, and every
other session that ended so. Why one did not come back is kept in
:mod:`~kohakuterrarium.terrarium.multi_node.away.returns`; what may work a little later is
tried again a few times.
"""

import asyncio
from collections.abc import Awaitable, Callable, Collection, Mapping
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

from fastapi import HTTPException

from kohakuterrarium.api.caller.work_folders import WorkFolders
from kohakuterrarium.api.routes.persistence.resume.cluster import ClusterMember
from kohakuterrarium.api.routes.persistence.resume.missed import (
    gave_way,
    keep_in_team,
)
from kohakuterrarium.errors import error_text
from kohakuterrarium.machines.passing import may_pass
from kohakuterrarium.session.files import same_session
from kohakuterrarium.session.machines.holder import REMOVED_KEY, TEAM_KEY
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.repair.check import is_damaged
from kohakuterrarium.session.repair.damage import damaged_error
from kohakuterrarium.session.vault.lenient import is_file_damage
from kohakuterrarium.studio.persistence.resume.one_at_a_time import (
    by_itself,
    leave_as_it_is,
)
from kohakuterrarium.studio.persistence.store import resolve_session_path_in
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions.cluster.fold import absent_members
from kohakuterrarium.studio.sessions.cluster.members import (
    creatures_in,
    saved_creatures,
)
from kohakuterrarium.terrarium.multi_node.away.absent import expect_back, not_removed
from kohakuterrarium.terrarium.multi_node.away.returns import FailedReturn, Place
from kohakuterrarium.terrarium.multi_node.bridges import hear_again
from kohakuterrarium.terrarium.multi_node.group.settle import join_channels
from kohakuterrarium.terrarium.multi_node.record import (
    HOST_NODE,
    record_of,
    teams_changed,
)
from kohakuterrarium.terrarium.multi_node.routing import graph_homes, machines_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# In the metadata of a saved session: False once its conversation was ended.
OPEN_KEY = "conversation_open"

# Resumes the session of a file with those of its team that run or can; gives those
# that did not come back, each with the error that kept it away.
Rejoin = Callable[
    [Any, Path, WorkFolders, Place | None], Awaitable[Mapping[Place, Exception]]
]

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


async def _if_read(path: Path, stays: Awaitable[bool]) -> bool:
    """The answer of ``stays`` about a file, False for one that cannot be read: its own
    resume says what is wrong with it, and the others do not wait for that."""
    try:
        return await stays
    except Exception as exc:  # noqa: BLE001 - said by its own resume
        logger.warning("a session is not read", path=str(path), error=error_text(exc))
        return False


async def may_return(service: Any, path: Path, node: str) -> bool:
    """Whether a session is to come back by itself, as far as its file can be read."""
    return not await _if_read(path, stays_away(service, path, node))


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
        if (
            one.sid in running
            or path is None
            or await may_return(service, path, one.on_node)
        ):
            returning.append(one)
    for one in absent:
        path = await asyncio.to_thread(find, one)
        if path is None or not (
            _is_to_stop(service, path) or await _if_read(path, _has_ended(path))
        ):
            expected.append(one)
    return returning, expected


async def without_ended(
    there: Collection[ClusterMember],
    running: Collection[str],
    asked: Path,
    find: Callable[[ClusterMember], Path | None],
) -> list[ClusterMember]:
    """Those of a team to resume when the session of ``asked`` is opened.

    A member that was ended comes back only when it is asked for itself, or with a team
    that rests and whose session of ``asked`` was ended too, or is away while all of
    ``there`` were ended.
    """
    if not running and await _has_ended(asked):
        return list(there)
    left = []
    for one in there:
        path = await asyncio.to_thread(find, one)
        own = path is None or same_session(path, asked)
        ended = not own and await _if_read(path, _has_ended(path))
        if one.sid in running or not ended:
            left.append(one)
    return left or list(there)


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


async def bring_back(
    service: Any, path: Path, place: Place | None = None, *, again: bool = False
) -> None:
    """Resume the session of a file with its team, or alone if it is to come back so.

    Why one of them did not come back is noted; ``again`` when this follows such a
    note by itself. ``place`` is where the session of ``path`` is missed, if it is one of
    a worker or of a team that runs.
    """
    if not _rejoin or service not in _folders:
        return
    try:
        folders = await asyncio.to_thread(folders_of, service)
        with by_itself():
            missed = await _rejoin[0](service, path, folders, place)
    except Exception as exc:  # noqa: BLE001 - a background step ends here
        missed = {place or (HOST_NODE, normalize_session_stem(path)): exc}
    for missing, exc in missed.items():
        own = path if missing == place else None
        await _note_failed(service, missing, exc, again=again, path=own)


async def keep_unread(
    service: Any,
    session_id: str,
    left_out: Collection[ClusterMember],
    find: Callable[[ClusterMember], Path | None],
) -> None:
    """Have those members of this computer that a running team was resumed without, for
    their files cannot be read, stay in it."""
    unread = set()
    for one in left_out:
        path = await asyncio.to_thread(find, one) if one.on_node == HOST_NODE else None
        try:
            if path is not None:
                await _has_ended(path)
        except Exception:  # noqa: BLE001 - said by its own resume
            unread.add((one.on_node, one.file or one.sid))
    home = graph_homes(service).get(session_id, HOST_NODE)
    keep_in_team(service, unread, {(home, session_id)}, here_too=True)


async def note_unread(
    service: Any, session_id: str, unread: Mapping[Place, tuple[Path, Exception]]
) -> list[dict[str, Any]]:
    """Have the members of a running session whose files cannot be read stand in its team,
    each with the reason; the creatures it misses. ``unread`` has the file of each."""
    home = graph_homes(service).get(session_id, HOST_NODE)
    keep_in_team(service, unread, {(home, session_id)}, here_too=True)
    for place, (path, exc) in unread.items():
        await _note_failed(service, place, exc, path=path)
    return absent_members(service, session_id)


async def _note_failed(
    service: Any,
    place: Place,
    exc: Exception,
    *,
    again: bool = False,
    path: Path | None = None,
) -> None:
    """Keep why a session did not come back, for the user and for the next try.

    One of this computer, unless its ``path`` is given, is in the list of what ran here,
    with its own reason.
    """
    node, graph_id = place
    if gave_way(exc) and place not in record_of(service).returns.given_up:
        # Whoever stopped it does not want it back.
        record_of(service).returns.settle_graphs({graph_id})
        return
    noted, path = node != HOST_NODE or path is not None, path or _file_of(
        service, place
    )
    note: FailedReturn | None = None
    if noted:
        returns = record_of(service).returns
        creatures = returns.had.get(place) or await asyncio.to_thread(
            creatures_in, path, graph_id
        )
        note = returns.fail(
            place,
            await asyncio.to_thread(_reason, exc, path),
            str(path),
            not_removed(service, graph_id, creatures, node),
            # Only what a worker misses is tried again by itself.
            may_pass=node != HOST_NODE and may_pass(exc),
            again=again,
        )
    logger.warning(
        "a session did not come back",
        node=node,
        path=str(path),
        error=error_text(exc),
        again_at=note and note.again_at,
    )


def _file_of(service: Any, place: Place) -> Path:
    """The file of a session that is missed."""
    failed = record_of(service).returns.failed.get(place)
    if place[0] == HOST_NODE and failed is not None:
        return Path(failed.path)
    return service.mirror.path_of(place[1])


def _reason(exc: Exception, path: Path) -> str:
    """What an error says to the user of the session in ``path`` (requires blocking)."""
    if is_file_damage(exc) and path.is_file() and is_damaged(path):
        exc = damaged_error(path)
    if not isinstance(exc, HTTPException):
        return error_text(exc)
    if isinstance(exc.detail, dict):
        return str(exc.detail.get("message") or exc.detail.get("code") or exc.detail)
    return str(exc.detail)


async def _bring_one_back(service: Any, place: Place, *, again: bool = False) -> None:
    """Resume one session of a worker that is missed; an old reason goes or is renewed."""
    returns = record_of(service).returns
    before = returns.failed.get(place)
    if is_missed(service, place):
        alone = place in returns.cut_off
        if alone:
            returns.coming.add(place)
        path = _file_of(service, place)
        await bring_back(service, path, place, again=again)
        # One that a new connection interrupts is still coming.
        if alone and place[0] in service.connected_nodes():
            returns.coming.discard(place)
    if before is not None and returns.failed.get(place) is before:
        returns.failed.pop(place)


async def bring_members_back(service: Any, node: str) -> None:
    """Resume on a machine that is back what the running teams miss of it."""
    record = record_of(service)
    rejoining = record.returns.rejoining
    due = sorted(
        one
        for one in record.awaited - record.returns.given_up
        if one[0] == node and _is_missed_by_team(service, one)
    )
    rejoining.update(due)
    try:
        for place in due:
            missed = _is_missed_by_team(service, place)
            if missed and place not in record.returns.given_up:
                path = service.mirror.path_of(place[1])
                if await may_return(service, path, node):
                    await _bring_one_back(service, place)
                elif await asyncio.to_thread(_is_removed, path):
                    record.forget([place[1]])
                    teams_changed(service)
            rejoining.discard(place)
    finally:
        rejoining.difference_update(due)
    # What the first of them hear waited for the others.
    if record.unheard:
        await hear_again(service)


def _is_removed(path: Path) -> bool:
    """Whether the last creature of a session was removed (requires blocking)."""
    return bool(read_session_meta(path, keys=(REMOVED_KEY,)).get(REMOVED_KEY))


def _has_leader_here(path: Path, folder: Path) -> bool:
    """Whether the team of a session has one of this computer that can be read, and so
    comes back with that one (requires blocking)."""
    for one in read_session_meta(path, keys=(TEAM_KEY,)).get(TEAM_KEY) or ():
        if one.get("on_node") != HOST_NODE:
            continue
        try:
            here = resolve_session_path_in(one.get("file") or one["sid"], folder)
            if here is not None:
                read_session_meta(here, keys=(TEAM_KEY,))
            return True
        except Exception as exc:  # noqa: BLE001 - said by its own resume
            logger.warning("a session is not read", session=one, error=error_text(exc))
    return False


async def _comes_by_itself(service: Any, place: Place) -> bool:
    """Whether a session is still to come back, and not with one of this computer."""
    node, graph_id = place
    mirror = service.mirror
    path = mirror.path_of(graph_id)
    if graph_id in graph_homes(service) or not path.exists():
        return False
    try:
        if mirror.owner_of(graph_id) != node:
            return False
        if await asyncio.to_thread(_has_leader_here, path, mirror.folder.parent):
            return False
        return not await stays_away(service, path, node)
    except Exception as exc:  # noqa: BLE001 - one file must not hold up the others
        await _note_failed(service, place, exc)
        return False


async def bring_sessions_back(service: Any, node: str) -> None:
    """Resume on a machine what ended with its last process.

    A team with a session of this computer comes back with that one, and what a team
    misses whose machine came a moment after this one comes back to it. What does not
    come back is ``cut off`` until it is resumed or ended; what a new connection
    interrupts waits.
    """
    returns = record_of(service).returns
    to_teams: set[Place] = set()
    try:
        for place in {o for o in returns.cut_off - returns.given_up if o[0] == node}:
            if _is_missed_by_team(service, place):
                if place not in returns.failed:
                    to_teams.add(place)
            elif await _comes_by_itself(service, place):
                returns.coming.add(place)
        returns.rejoining |= to_teams
    finally:
        returns.settling.discard(node)
    for place in sorted(one for one in returns.coming if one[0] == node):
        if await _comes_by_itself(service, place):
            await _bring_one_back(service, place)
        elif node in service.connected_nodes():
            returns.coming.discard(place)
    if to_teams:
        try:
            await bring_members_back(service, node)
        finally:
            returns.rejoining -= to_teams
    teams_changed(service)


async def keep_trying(service: Any, node: str) -> None:
    """Bring back a little later what a passing failure kept away from a machine, and at
    once what a team misses that was resumed as the machine came.

    Runs for as long as that is connected; each session is tried a few times only, see
    :data:`~kohakuterrarium.terrarium.multi_node.away.returns.WAITS`.
    """
    returns = record_of(service).returns
    while True:
        for place in await returns.due(node):
            await _bring_one_back(service, place, again=True)
            returns.rejoining.discard(place)


def _is_missed_by_team(service: Any, place: Place) -> bool:
    """Whether a session does not run and others of its team do."""
    record, running = record_of(service), graph_homes(service).keys()
    if place not in record.awaited or place[1] in running:
        return False
    return bool(record.team_of(service, place[1]) & running)


def is_missed(service: Any, place: Place) -> bool:
    """Whether a session of a worker is still to come back, alone or to its team."""
    if place in record_of(service).returns.cut_off:
        return place[1] not in graph_homes(service)
    return _is_missed_by_team(service, place)


def missed_sessions(service: Any) -> dict[Place, FailedReturn]:
    """The sessions of workers that failed to come back and still do not run."""
    failed = record_of(service).returns.failed
    return {place: why for place, why in failed.items() if is_missed(service, place)}


async def try_now(service: Any, place: Place) -> FailedReturn | None:
    """Bring a session back because the user asks for it; why it failed again."""
    await _bring_one_back(service, place)
    return missed_sessions(service).get(place)


def leave_to_user(service: Any, place: Place) -> None:
    """Try a session no more by itself and forget why it did not come back.

    A try that runs ends; the others of its team go on.
    """
    path = _file_of(service, place)
    record_of(service).returns.dismiss(place)
    leave_as_it_is(path)
    teams_changed(service)


async def expect_members(
    service: Any,
    session_id: str,
    absent: Collection[ClusterMember],
    session_dir: Path,
    *,
    resumed: Collection[str] = (),
) -> list[dict[str, Any]]:
    """Keep ``absent`` in the team of a running session; the creatures it misses.

    ``resumed`` are the graphs that came back with it. Some may be joined to it only by
    an absent one.
    """
    beside = (graph_homes(service).get(session_id, HOST_NODE), session_id)
    graphs = {session_id}
    for member in absent:
        path = await asyncio.to_thread(
            resolve_session_path_in, member.file or member.sid, session_dir
        )
        if path is None:
            continue
        graph_id = normalize_session_stem(path)
        creatures = await asyncio.to_thread(creatures_in, path, graph_id)
        if expect_back(service, graph_id, creatures, member.on_node, beside):
            graphs.add(graph_id)
    if len(graphs) > 1:
        team = record_of(service).team_of(service, session_id)
        await join_channels(service, {*team, *resumed})
        # Its creatures learn whom they work with from the next list.
        homes = machines_of(service, {*team, *resumed})
        await service.list_creatures(nodes=set(homes.values()))
    return absent_members(service, session_id)


__all__ = [
    "bring_back",
    "bring_members_back",
    "bring_sessions_back",
    "by_presence",
    "expect_members",
    "is_missed",
    "keep_trying",
    "keep_unread",
    "know_folders",
    "leave_to_user",
    "may_return",
    "missed_sessions",
    "note_unread",
    "one_team_at_a_time",
    "rejoins_teams",
    "stays_away",
    "try_now",
    "who_returns",
    "without_ended",
]
