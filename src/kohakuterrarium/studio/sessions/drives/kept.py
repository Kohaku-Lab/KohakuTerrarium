"""Read the Drives of creatures that cannot answer from the files of this computer.

Their machine is away, or the node process here is held up.

Nothing is changed or woken here: only the machine that runs a session does that.
"""

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any, TypeVar

from kohakuterrarium.studio.node.sessions.here import directory_of
from kohakuterrarium.terrarium.drive.errors import DriveNotFoundError
from kohakuterrarium.terrarium.drive.models import ActorRef, DriveRecord
from kohakuterrarium.terrarium.drive.requests import DriveQuery
from kohakuterrarium.terrarium.drive.service.reads import DriveHistoryReadMixin
from kohakuterrarium.terrarium.drive.service.wire import DriveView
from kohakuterrarium.terrarium.drive.snapshot.stopped import stop_in
from kohakuterrarium.terrarium.drive.store.migration import drive_sidecar_path
from kohakuterrarium.terrarium.drive.store.store import (
    SqliteDriveRepository,
    open_running_drive_repository,
)
from kohakuterrarium.terrarium.multi_node.own.held_up import unless_held_up
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.routing import graph_homes

Answer = TypeVar("Answer")


@dataclass(frozen=True)
class Parts:
    """One graph of a session that can be asked, and the copies of those that are away."""

    there: str | None
    copies: tuple[Path, ...]
    # The machine of the session, when that is away.
    machine: str | None


def parts_of(service: Any, session_id: str) -> Parts:
    """Where the Drives of a session with its team are now."""
    record, homes = record_of(service), graph_homes(service)
    team = {session_id, *record.team_of(service, session_id)}
    away = {one for one in team if one not in homes and record.holder(one)}
    there = [one for one in (session_id, *sorted(team)) if one not in away]
    mirror = getattr(service, "mirror", None)
    copies = [mirror.path_of(one) for one in sorted(away)] if mirror else []
    machine = record.holder(session_id) if session_id in away else None
    found = tuple(path for path in copies if path.exists())
    return Parts(next(iter(there), None), found, machine)


@dataclass(frozen=True)
class _KeptGraph:
    """What the reads of a history need of the manager of a graph."""

    repository: SqliteDriveRepository

    def __post_init__(self) -> None:
        for name in ("get_assignment", "list_progress", "list_deliveries"):
            object.__setattr__(self, name, getattr(self.repository, name))


class KeptDrives(DriveHistoryReadMixin):
    """The reads of a Drive service, from the copies of sessions that are away."""

    def __init__(self, repositories: Sequence[SqliteDriveRepository]) -> None:
        self._graphs = [_KeptGraph(one) for one in repositories]

    def _drive_runtime(self) -> None:
        return None

    async def _find_manager(
        self, _runtime: None, drive_id: str
    ) -> tuple[_KeptGraph, DriveRecord] | None:
        for graph in self._graphs:
            if (record := await graph.repository.get(drive_id)) is not None:
                return graph, record
        return None

    async def holds(self, drive_id: str) -> bool:
        """Whether one of the copies has the Drive."""
        return await self._find_manager(None, drive_id) is not None

    async def assert_drive_in_graph(
        self, drive_id: str, graph_id: str, **_who: Any
    ) -> None:
        if not await self.holds(drive_id):
            raise DriveNotFoundError(f"no Drive {drive_id!r} in graph {graph_id!r}")

    async def get_drive(
        self, drive_id: str, *, actor: ActorRef, is_privileged: bool = False
    ) -> DriveView | None:
        found = await self._find_manager(None, drive_id)
        return None if found is None else await _view(*found)

    async def list_drives(
        self,
        *,
        actor: ActorRef,
        graph_id: str | None = None,
        is_privileged: bool = False,
        **filters: Any,
    ) -> tuple[DriveView, ...]:
        """The Drives of every copy; which graph is asked for is settled before."""
        query = DriveQuery(**filters)
        return tuple(
            [
                await _view(graph, record)
                for graph in self._graphs
                for record in await graph.repository.list_drives(query)
            ]
        )


async def _view(graph: _KeptGraph, record: DriveRecord) -> DriveView:
    assignment = await graph.repository.get_assignment(record.drive_id)
    stopped = await stop_in(graph.repository, record, assignment)
    return DriveView(
        record=record,
        assignee_creature_id=getattr(assignment, "assignee_creature_id", None),
        assignment_state=getattr(assignment, "assignment_state", None),
        # What can be done with it is up to its machine.
        availability=None,
        durability=graph.repository.durability,
        stopped=stopped.to_dict() if stopped else None,
    )


@asynccontextmanager
async def kept_drives(
    copies: Sequence[Path],
    opens: Callable[[Path], SqliteDriveRepository] = SqliteDriveRepository,
) -> AsyncIterator[KeptDrives]:
    """The Drives beside these files of sessions, open until the end of the block."""
    async with AsyncExitStack() as opened:
        repositories = []
        for path in copies:
            if (drives := Path(drive_sidecar_path(path))).exists():
                repositories.append(opens(drives))
                opened.push_async_callback(repositories[-1].close)
        yield KeptDrives(repositories)


async def read_running(
    service: Any, graph_id: str, read: Callable[[Any], Awaitable[Answer]]
) -> Answer:
    """What ``read`` finds with ``service``, or in the file while that is held up."""
    directory = directory_of(service)
    path = directory and directory.path(graph_id)
    if not path:
        return await read(service)

    async def saved() -> Answer:
        async with kept_drives([path], open_running_drive_repository) as kept:
            return await read(kept)

    return await unless_held_up(directory, partial(read, service), saved)


async def read_drive(
    service: Any,
    session_id: str,
    drive_id: str,
    read: Callable[[Any], Awaitable[Answer]],
) -> Answer:
    """What ``read`` finds of one Drive where it runs, or here while that cannot answer."""
    parts = parts_of(service, session_id)
    async with kept_drives(parts.copies) as kept:
        if await kept.holds(drive_id):
            return await read(kept)
    return await read_running(service, parts.there or session_id, read)


__all__ = [
    "KeptDrives",
    "Parts",
    "kept_drives",
    "parts_of",
    "read_drive",
    "read_running",
]
