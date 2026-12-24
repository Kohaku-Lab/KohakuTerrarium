"""What a team across machines is called: as its first session is.

That is the one with the smallest id, which has nothing to do with who joined whom. When
sessions of several machines join, it is given the name the rule for joined sessions
keeps, and gets its own back once it is apart from the one it was called after.
"""

import asyncio
from typing import TYPE_CHECKING, Any

from kohakuterrarium.studio.node.sessions.here import ask_here
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium.graph.topology import successor
from kohakuterrarium.terrarium.multi_node.cluster import groups_of
from kohakuterrarium.terrarium.multi_node.names import is_here, places
from kohakuterrarium.terrarium.multi_node.record import HOST_NODE, record_of
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.terrarium.session.joined_name import Named, name_that_stays
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)


class TeamNames:
    """Names the teams of one service."""

    def __init__(self, service: "MultiNodeTerrariumService") -> None:
        self._service = service
        # Graph -> its team, as it was at the last look.
        self._teams: dict[str, frozenset[str]] = {}
        # Graphs that lost somebody of their team since.
        self._apart: set[str] = set()
        self._task: asyncio.Task[None] | None = None

    async def before(self, one: str, other: str, into: str) -> Named | None:
        """The name two graphs keep when they join, ``into`` being one or none of them.

        None where the machine they are on names them itself, or while a saved
        team comes back.
        """
        service, record = self._service, record_of(self._service)
        teams = [record.team_of(service, graph_id) for graph_id in (one, other)]
        homes = [await self._found(graph_id) for team in teams for graph_id in team]
        if len({*homes}) < 2 or record.gathering:
            return None
        leads = {min(team): team for team in teams}
        joined = min(record.team_of(service, into)) if into else ""
        return name_that_stays([await self._named(*o) for o in leads.items()], joined)

    async def keep(self, stays: Named, graph_id: str) -> None:
        """Call the session of ``graph_id`` so, and remember its own name."""
        team = record_of(self._service).team_of(self._service, graph_id)
        lead = min(team)
        now = await self._named(lead, team)
        if not stays.name or (now.name, now.chosen) == (stays.name, stays.chosen):
            return
        source = stays.graph_id if stays.graph_id in team - {lead} else ""
        given = {"name": stays.name, "chosen": stays.chosen, "source": source}
        await self._tell(lead, "sessions.lend_name", **given)

    def look(self) -> None:
        """Give sessions that are not in a team any more their own names back, soon."""
        record = record_of(self._service)
        links = {*self._service._cluster_links, *record.links}
        teams = {
            graph_id: frozenset(team)
            for team in groups_of(links).values()
            for graph_id in team
        }
        self._apart |= {
            graph_id
            for graph_id, team in self._teams.items()
            if team - teams.get(graph_id, {graph_id})
        }
        self._teams = teams
        if self._apart and (self._task is None or self._task.done()):
            try:
                self._task = asyncio.get_running_loop().create_task(self._part())
            except RuntimeError:
                return

    async def _part(self) -> None:
        # A change under way moves links one after the other.
        async with self._service._cluster_lock():
            while self._apart:
                await self._own_name(self._apart.pop())

    async def _own_name(self, graph_id: str) -> None:
        service, record = self._service, record_of(self._service)
        away = {graph for _node, graph in record.away.values()}
        others = {place[0] for place in places(service)} | away
        others -= record.team_of(service, graph_id)
        ended = {g for g in record.went_on if successor(record.went_on, g) in others}
        if self._home(graph_id):
            apart = sorted(others | ended)
            await self._tell(graph_id, "sessions.own_name", apart_from=apart)

    async def _found(self, graph_id: str) -> str:
        """The connected machine of a graph, also of one that has just begun."""
        if not self._home(graph_id):
            await self._service.list_creatures()
        return self._home(graph_id)

    def _home(self, graph_id: str) -> str:
        """The connected machine of a graph, empty for none."""
        if is_here(self._service, graph_id=graph_id):
            return HOST_NODE
        return graph_homes(self._service).get(graph_id, "")

    async def _named(self, lead: str, team: set[str]) -> Named:
        fact = await self._ask(lead, "sessions.name_fact") or {}
        known = meta_for(self._service).get(lead) or {}
        members = {place[2] for place in places(self._service) if place[0] in team}
        return Named(
            lead,
            fact.get("name") or known.get("name") or "",
            bool(fact.get("chosen")),
            len(members),
            fact.get("created") or known.get("created_at") or "",
        )

    async def _tell(self, graph_id: str, operation: str, **args: Any) -> None:
        name = await self._ask(graph_id, operation, **args)
        meta = meta_for(self._service).get(graph_id)
        if name and meta is not None:
            meta["name"] = name

    async def _ask(self, graph_id: str, operation: str, **args: Any) -> Any:
        """Ask the machine of a graph; None from one that is away or too old."""
        args = {"session_id": graph_id, **args}
        try:
            node = await self._found(graph_id)
            if node == HOST_NODE:
                return await ask_here(self._service, operation, **args)
            return await self._service.node_call(operation, args, node=node)
        except Exception as exc:  # noqa: BLE001 - the team goes on under another name
            logger.info("a team is not named", session_id=graph_id, error=str(exc))
            return None


__all__ = ["TeamNames"]
