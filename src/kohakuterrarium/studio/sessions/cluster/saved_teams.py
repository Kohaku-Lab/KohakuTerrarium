"""Keep in the saved files which sessions, on which machines, are one team.

A host that starts again knows a team from there, and who is away from
:mod:`~kohakuterrarium.studio.sessions.cluster.known_machines`. The files are those on
this computer: the host's copy of a session that runs on a worker.
"""

import asyncio
import time
from collections.abc import Collection, Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from kohakuterrarium.studio.node.sessions.here import ask_here, paths_here
from kohakuterrarium.studio.persistence.session_index import (
    open_session_index,
    read_entry_from_disk,
)
from kohakuterrarium.studio.persistence.viewer.paths import listing_folder
from kohakuterrarium.studio.sessions.cluster.known_machines import KnownMachines
from kohakuterrarium.studio.sessions.cluster.members import saved_id, saved_member
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium.multi_node.cluster import groups_of
from kohakuterrarium.terrarium.multi_node.record import (
    HOST_NODE,
    is_being_resumed,
    record_of,
)
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)

# The machine and the graph of a member.
Place = tuple[str, str]
# A place with the file, which gives the member its name and is another after a join.
Member = tuple[str, str, Path]


def _show_in_lists(copy: Path) -> None:
    """Have the lists of saved sessions say what the host's copy of one says now."""
    entry = read_entry_from_disk(copy) if copy.is_file() else None
    if entry is not None:
        index = open_session_index(listing_folder(copy))
        index.upsert(entry.with_known(index.get(entry.filename)))


class SavedTeams:
    """Writes the teams of one service in the background, the newest last.

    Only of sessions that run or whose machine is away: one that was stopped keeps
    the team it had.
    """

    def __init__(
        self, service: "MultiNodeTerrariumService", machines: KnownMachines
    ) -> None:
        self._service = service
        self._machines = machines
        # File -> its graph, and the team it names; without those not known yet.
        self._filed: dict[Path, tuple[str, frozenset[Member]]] = {}
        # Graphs whose files may name another team.
        self._unsure: set[str] = set()
        # Graphs that lost their last creature, or are found to have one: since when they
        # have none, and the file of those on this computer.
        self._removed: dict[str, tuple[float | None, Path | None]] = {}
        self._task: asyncio.Task[None] | None = None
        self._again = False
        # When what is not written yet began to change.
        self._since: float | None = None
        self._timer: asyncio.TimerHandle | None = None
        self._closed = False

    def look(self) -> None:
        """Write soon what changed; cheap when nothing did."""
        if self._closed:
            return
        due = self._machines.due_in()
        news = self._filed or self._unsure or self._removed or self._links()
        if not (news or due == 0):
            return
        self._again = True
        self._since = self._since or time.time()
        if self._task is not None and not self._task.done():
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._task = loop.create_task(self._run())

    async def settled(self) -> None:
        """Return once everything that changed until now is written."""
        self.look()
        while self._task is not None and not self._task.done():
            await asyncio.wait([self._task])

    async def close(self) -> None:
        """Write what changed and when the machines were here; nothing after that."""
        if self._closed:
            return
        await self.settled()
        self._closed = True
        if self._timer is not None:
            self._timer.cancel()
        await self._save_machines()

    def stopped(self, graph_ids: Collection[str]) -> None:
        """Leave the files as they are of a team that was stopped as a whole."""
        for path, (graph_id, _team) in list(self._filed.items()):
            if graph_id in graph_ids:
                del self._filed[path]

    def check(self, graph_ids: Iterable[str]) -> None:
        """Have the files of these graphs name the team they are in now, also none."""
        self._unsure |= set(graph_ids)
        self.look()

    def removed(self, graph_id: str, *, is_so: bool = True) -> None:
        """Have the file of a graph say that its last creature was removed, or that it
        was not. It goes on naming the team it was in, and is no running session."""
        if is_so:
            meta_for(self._service).pop(graph_id, None)
        filed = (member for _graph, team in self._filed.values() for member in team)
        own = (p for node, one, p in filed if one == graph_id and node == HOST_NODE)
        self._removed[graph_id] = (time.time() if is_so else None, next(own, None))
        self.look()

    def _links(self) -> set[frozenset[Place]]:
        record = record_of(self._service)
        return {*self._service._cluster_links, *record.links}

    async def _run(self) -> None:
        while self._again:
            self._again = False
            at, self._since = self._since or time.time(), None
            try:
                await self._write_changed(at)
            except Exception:
                logger.exception("the teams of sessions were not saved")
            if self._machines.due_in() == 0:
                await self._save_machines()
        if self._timer is not None:
            self._timer.cancel()
        due = self._machines.due_in()
        if due is not None:
            self._timer = asyncio.get_running_loop().call_later(due, self._see_again)

    def _see_again(self) -> None:
        self._machines.see_again()
        self.look()

    async def _save_machines(self) -> None:
        try:
            await self._machines.save()
        except OSError as exc:
            logger.warning("the machines that are here are not saved", error=str(exc))

    async def _write_removed(self) -> None:
        """Save who was removed; what cannot be written now is tried with the next change."""
        for graph_id, told in list(self._removed.items()):
            at, here = told
            try:
                # The engine of this computer has written it into its own file.
                if here is None:
                    await self._service.mirror.note_removed(graph_id, at)
                path = here or self._copy_of(graph_id)
                await asyncio.to_thread(_show_in_lists, path)
            except Exception as exc:  # noqa: BLE001 - it is tried after the next change
                logger.warning("not saved as removed", graph=graph_id, error=str(exc))
                continue
            if self._removed.get(graph_id) is told:
                del self._removed[graph_id]

    async def _write_changed(self, at: float) -> None:
        await self._write_removed()
        links = self._links()
        places = {graph: (node, graph) for link in links for node, graph in link}
        teams = {
            graph: frozenset(places[one] for one in members)
            for members in groups_of(links).values()
            for graph in members
        }
        files = self._files(places)
        for path in list(self._filed):
            if path not in files.values():
                del self._filed[path]
        entries: dict[str, dict[str, str]] = {}
        for graph_id, path in files.items():
            team = teams.get(graph_id, frozenset())
            if not all(one in files for _node, one in team):
                # A session of this computer is not back yet; it is known by its file.
                continue
            named = frozenset((node, one, files[one]) for node, one in team)
            filed = self._filed.get(path, ("", frozenset()))[1]
            same = filed == named and graph_id not in self._unsure
            if same or is_being_resumed(self._service, graph_id):
                continue
            members = []
            for node, one in sorted(team, key=lambda place: place[1]):
                if one not in entries:
                    own = files[one]
                    name = await asyncio.to_thread(saved_id, own)
                    entries[one] = saved_member(name, node, own)
                members.append(entries[one])
            if await self._write(graph_id, path, members, at):
                self._filed[path] = (graph_id, named)
                self._unsure.discard(graph_id)

    def _files(self, places: dict[str, Place]) -> dict[str, Path]:
        """The files to look at: of graphs that have a team or had one, and are not over."""
        service, record = self._service, record_of(self._service)
        here, homes = paths_here(service), graph_homes(service)
        found = {
            graph_id: path
            for graph_id, path in here.items()
            if graph_id in places or graph_id in self._unsure or path in self._filed
        }
        before = {graph_id for graph_id, _team in self._filed.values()} | self._unsure
        for graph_id in (before | places.keys()) - here.keys():
            node = homes.get(graph_id) or record.worker_of(graph_id)
            node = node or places.get(graph_id, (HOST_NODE,))[0]
            if node != HOST_NODE:
                found[graph_id] = self._copy_of(graph_id)
        return found

    def _copy_of(self, graph_id: str) -> Path:
        return self._service.mirror.path_of(graph_id)

    async def _write(
        self, graph_id: str, path: Path, members: list[dict[str, str]], at: float
    ) -> bool:
        """Write the team of one session, empty for none; whether that was done."""
        try:
            if graph_id in paths_here(self._service):
                told = {"name": graph_id, "members": members, "at": at}
                await ask_here(self._service, "sessions.note_team", **told)
            else:
                await self._service.mirror.note_team(graph_id, members, at)
                await asyncio.to_thread(_show_in_lists, path)
        except Exception as exc:  # noqa: BLE001 - it is tried after the next change
            logger.warning("a team is not saved", path=str(path), error=str(exc))
            return False
        return True


__all__ = ["SavedTeams"]
