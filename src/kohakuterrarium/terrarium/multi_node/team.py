"""Keep what a team shares the same on every machine that holds a part of its graph.

These are its notes, its MCP servers, what the user always allows in the session and what the user
called decisions in its channels.
"""

import asyncio
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.config.attention import newer_block
from kohakuterrarium.core.config.session_servers import SessionServers
from kohakuterrarium.core.memory.team.board import TeamBoard
from kohakuterrarium.core.memory.team.record import TeamRecord
from kohakuterrarium.session.store.records.rooms import newer_mark
from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.channels.reading import cluster_members_for
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)

ANSWER_SECONDS = 5.0


class TeamSync:
    """Reads what every part has, joins it, and gives each part what it lacks.

    A machine that is away is asked again when it is back.
    """

    def __init__(self, service: "MultiNodeTerrariumService") -> None:
        self._service = service
        # Graph that is being read -> whether it changed again meanwhile.
        self._running: dict[str, bool] = {}
        self._tasks: set[asyncio.Task] = set()

    def wake(self, graph_id: str) -> None:
        """Bring the parts of a graph together soon; nothing for one on one machine."""
        if graph_id in self._running:
            self._running[graph_id] = True
            return
        if len(cluster_members_for(self._service, graph_id)) < 2:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._running[graph_id] = False
        task = loop.create_task(self._run(graph_id))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def wake_node(self, node_id: str) -> None:
        """Bring together every graph that has a part on ``node_id``."""
        ends = [end for link in self._service._cluster_links for end in link]
        for graph_id in {graph for node, graph in ends if node == node_id}:
            self.wake(graph_id)

    async def close(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._running.clear()

    async def _run(self, graph_id: str) -> None:
        try:
            again = True
            while again:
                self._running[graph_id] = False
                await self.sync(graph_id)
                again = self._running[graph_id]
        finally:
            self._running.pop(graph_id, None)

    async def sync(self, graph_id: str) -> None:
        """Read, join and hand out what a graph shares once."""
        members = [
            member
            for member in cluster_members_for(self._service, graph_id)
            if member[0] in self._service._remotes
        ]
        await asyncio.gather(
            self._share_notes(members),
            self._share_servers(members),
            self._share_approvals(members),
            self._share_decisions(members),
            self._share_attention(members),
        )

    async def _share_decisions(self, members: list[tuple[str, str]]) -> None:
        parts = await self._ask(members, "rooms.team_read", {})
        newest: dict[str, list[Any]] = {}
        for marks in parts.values():
            for message_id, mark in marks.items():
                newest[message_id] = newer_mark(newest.get(message_id, mark), mark)
        behind = [one for one, marks in parts.items() if marks != newest]
        await self._ask(behind, "rooms.team_join", {"marks": newest})

    async def _share_attention(self, members: list[tuple[str, str]]) -> None:
        """Have each channel say everywhere what was said last of when it is read."""
        parts = await self._ask(members, "rooms.attention_read", {})
        newest: dict[str, Any] = {}
        for channels in parts.values():
            for name, block in channels.items():
                newest[name] = newer_block(newest.get(name), block)
        behind = [one for one, channels in parts.items() if channels != newest]
        await self._ask(behind, "rooms.attention_join", {"channels": newest})

    async def _share_approvals(self, members: list[tuple[str, str]]) -> None:
        parts = await self._ask(members, "approvals.team_read", {})
        told = list(parts.values())
        behind = [one for one, part in parts.items() if any(part != p for p in told)]
        await self._ask(behind, "approvals.team_join", {"parts": told})

    async def _share_notes(self, members: list[tuple[str, str]]) -> None:
        answers = await self._ask(members, "memory.team_read", {})
        parts = {m: rows for m, rows in answers.items() if isinstance(rows, list)}
        board = TeamBoard()
        for rows in parts.values():
            board.join(rows)
        joined = board.rows()
        whole = _records(joined)
        behind = [m for m, rows in parts.items() if _records(rows) != whole]
        await self._ask(behind, "memory.team_join", {"rows": joined})

    async def _share_servers(self, members: list[tuple[str, str]]) -> None:
        parts = await self._ask(members, "team.mcp_read", {})
        board = SessionServers()
        for rows in parts.values():
            board.join(rows)
        joined = _by_name(board.rows())
        behind = [one for one, rows in parts.items() if _by_name(rows) != joined]
        await self._ask(behind, "team.mcp_join", {"rows": board.rows()})

    async def _ask(
        self, members: list[tuple[str, str]], name: str, args: dict[str, Any]
    ) -> dict[tuple[str, str], Any]:
        """The answers of the parts that gave one."""
        answers = await ask_each(
            (
                (
                    (node, graph),
                    self._service.service_for(node).node_call(
                        name, {**args, "graph_id": graph}
                    ),
                )
                for node, graph in members
            ),
            within=ANSWER_SECONDS,
        )
        found = {}
        for member, answer in answers:
            if isinstance(answer, BaseException):
                logger.info(
                    "team not brought together",
                    node=member[0],
                    asked=name,
                    error=str(answer),
                )
            else:
                found[member] = answer
        return found


def _by_name(rows: list[Any]) -> dict[str, Any]:
    return {str(row.get("name")): row for row in rows}


def _records(rows: list[Any]) -> dict[str, TeamRecord]:
    records = filter(None, map(TeamRecord.from_row, rows))
    return {record.change.name: record for record in records}
