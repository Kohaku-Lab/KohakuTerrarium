"""Keep which sessions run on which machine, and when each machine was here last.

A host that starts again knows from this who is away. What the sessions hold is read
from their files on this computer.
"""

import asyncio
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.vault.library import KohakuVaultError
from kohakuterrarium.studio.sessions.cluster.members import creatures_in
from kohakuterrarium.terrarium.multi_node.away.absent import know_away
from kohakuterrarium.terrarium.multi_node.record import HOST_NODE, Link, record_of
from kohakuterrarium.utils.file.atomic import (
    read_json,
    read_json_to_change,
    write_json,
)
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)

# In the session folder.
FILE_NAME = ".kt-machines.json"
# How old the time of a machine that is here may become on disk.
SEEN_EVERY = 300.0


@dataclass(frozen=True)
class Machine:
    """A machine with sessions; ``left`` is when it went away, None while it is here.

    ``process`` is the one that ran them, and ``links`` join them with sessions on other
    machines. Those with a session of this computer are known once that runs again.
    ``cut_off`` ended with an earlier process and did not come back yet; the user left
    ``given_up`` to be resumed by hand.
    """

    process: str
    sessions: frozenset[str]
    links: frozenset[tuple[Link, int]]
    left: float | None
    cut_off: frozenset[str] = frozenset()
    given_up: frozenset[str] = frozenset()

    def to_data(self, node: str, now: float) -> dict[str, Any]:
        return {
            "node": node,
            "server": run_state.SERVER_KEY,
            "seen": now if self.left is None else self.left,
            "process": self.process,
            "sessions": sorted(self.sessions),
            "links": sorted([sorted(link), refs] for link, refs in self.links),
            "cut_off": sorted(self.cut_off),
            "given_up": sorted(self.given_up),
        }


class KnownMachines:
    """The machines of one service in a file of its session folder."""

    def __init__(self, service: "MultiNodeTerrariumService", session_dir: Path) -> None:
        self._service = service
        self._path = session_dir / FILE_NAME
        self._saved: dict[str, Machine] = {}
        self._saved_at = 0.0
        self._is_old = False

    def due_in(self) -> float | None:
        """Seconds until the file is to be written: 0 for now, None for no need."""
        now = self._now()
        if now != self._saved or self._is_old:
            return 0.0
        if all(one.left is not None for one in now.values()):
            return None
        return max(0.0, self._saved_at + SEEN_EVERY - time.monotonic())

    def see_again(self) -> None:
        """Have the time of the machines that are here written anew."""
        self._is_old = True

    async def save(self) -> None:
        """Write what is known now."""
        self._is_old = False
        now = self._now()
        if not now and not self._saved:
            return
        at = time.time()
        rows = [one.to_data(node, at) for node, one in sorted(now.items())]
        self._saved, self._saved_at = now, time.monotonic()
        await asyncio.to_thread(self._write, rows)

    def expect(self) -> None:
        """Know the machines of the host before this one as away (requires blocking).

        A session counts whose conversation is open and that no other machine took.
        """
        service = self._service
        returns = record_of(service).returns
        for row in self._rows():
            if row.get("server") != run_state.SERVER_KEY:
                continue
            try:
                node, sessions = row["node"], {}
                for graph_id in row["sessions"]:
                    if (creatures := self._saved_on(graph_id, node)) is not None:
                        sessions[graph_id] = creatures
                links = {
                    frozenset((n, g) for n, g in link): refs
                    for link, refs in row["links"]
                }
                know_away(service, node, row["seen"], row["process"], sessions, links)
                noted = {
                    "cut_off": returns.cut_off,
                    "given_up": returns.given_up,
                }
                for key, places in noted.items():
                    left = [
                        one for one in row.get(key) or () if self._is_open_on(one, node)
                    ]
                    places |= {(node, one) for one in left}
            except (KeyError, TypeError, ValueError) as exc:
                logger.warning("a machine is not known any more", error=repr(exc))
        self._saved = self._now()

    def _saved_on(self, graph_id: str, node: str) -> list[Any] | None:
        """The creatures of an open session that runs on ``node``, None without one."""
        if not self._is_open_on(graph_id, node):
            return None
        return creatures_in(self._service.mirror.path_of(graph_id), graph_id)

    def _is_open_on(self, graph_id: str, node: str) -> bool:
        """Whether a saved session is of ``node`` and its conversation was not ended.

        So it counts too when its file cannot be read, which its return tells the user.
        """
        mirror = self._service.mirror
        path = mirror.path_of(graph_id)
        if not path.exists():
            return False
        try:
            if mirror.owner_of(graph_id) != node:
                return False
            return bool(read_session_meta(path).get("conversation_open", True))
        except (KohakuVaultError, OSError) as exc:
            logger.warning("a session is not read", path=str(path), error=str(exc))
            return True

    def _now(self) -> dict[str, Machine]:
        """The machines that have sessions, as the record knows them."""
        service, record = self._service, record_of(self._service)
        sessions: dict[str, set[str]] = {}
        for node, graph_id in {*record.away.values(), *record.returns.coming}:
            sessions.setdefault(node, set()).add(graph_id)
        for node, creatures in record.creatures.items():
            if node != HOST_NODE and node not in record.left:
                there = {one.graph_id for one in creatures}
                sessions[node] = {g for g in there if not record.is_elsewhere(g, node)}
        refs: Mapping[Link, int] = {
            **{link: 1 for link in service._cluster_links},
            **service._cluster_link_refs,
            **record.links,
        }
        cut_off, given_up = record.returns.cut_off, record.returns.given_up
        for node, _graph in cut_off | given_up:
            sessions.setdefault(node, set())

        def on(node: str, places: set[tuple[str, str]]) -> frozenset[str]:
            return frozenset(graph for machine, graph in places if machine == node)

        return {
            node: Machine(
                process=record.processes.get(node, ""),
                sessions=frozenset(graphs),
                cut_off=on(node, cut_off),
                given_up=on(node, given_up),
                links=frozenset(
                    (link, count)
                    for link, count in refs.items()
                    if HOST_NODE not in dict(link)
                    and any(end[0] == node and end[1] in graphs for end in link)
                ),
                left=record.left.get(node),
            )
            for node, graphs in sessions.items()
            if graphs or on(node, cut_off | given_up)
        }

    def _rows(self, read: Callable[[Path], Any] = read_json) -> list[dict[str, Any]]:
        rows = read(self._path)
        if not isinstance(rows, list):
            return []
        return [row for row in rows if isinstance(row, dict)]

    def _write(self, rows: list[dict[str, Any]]) -> None:
        # Another server may keep its sessions in the same folder.
        rows_there = self._rows(read_json_to_change)
        others = [r for r in rows_there if r.get("server") != run_state.SERVER_KEY]
        write_json(self._path, [*others, *rows])


__all__ = ["KnownMachines"]
