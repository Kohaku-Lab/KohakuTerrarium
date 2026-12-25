"""What a team across machines is called: all of its sessions have the same name.

When sessions of several machines join, each is given the name the rule for joined
sessions keeps, and gets its own back once it is apart from the one it was called after.
"""

import asyncio
from collections.abc import AsyncIterator, Collection, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from functools import partial
from typing import TYPE_CHECKING, Any
from weakref import WeakValueDictionary

from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.node.sessions.here import ask_here
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.studio.sessions.summary.edit import reindex, set_title
from kohakuterrarium.terrarium.graph.topology import successor
from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.cluster import groups_of
from kohakuterrarium.terrarium.multi_node.names import is_here, places
from kohakuterrarium.terrarium.multi_node.record import HOST_NODE, record_of
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.terrarium.multi_node.soon import ask_soon, list_until
from kohakuterrarium.terrarium.multi_node.team_name import Stays
from kohakuterrarium.terrarium.session.joined_name import (
    NAME_KEYS,
    Named,
    is_chosen,
    name_that_stays,
)
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)


@dataclass(eq=False)
class _Order:
    """What sessions are to be called; without a name, what a person or its machine
    says."""

    number: int
    name: str
    chosen: bool
    # The graphs whose machine was told, or could not be.
    done_for: set[str] = field(default_factory=set)


class TeamNames:
    """Names the teams of one service."""

    def __init__(self, service: "MultiNodeTerrariumService") -> None:
        self._service = service
        # Graph -> its team, as it was at the last look.
        self._teams: dict[str, frozenset[str]] = {}
        # Graphs that lost somebody of their team since.
        self._apart: set[str] = set()
        self._task: asyncio.Task[None] | None = None
        # Who gives names back now, each to one team.
        self._naming: dict[asyncio.Task[None], frozenset[str]] = {}
        # Graph -> the newest order what to call it, and who tells its machine now.
        self._orders: dict[str, _Order] = {}
        self._numbers = 0
        self._telling: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

    async def before(self, one: str, other: str, into: str) -> Stays | None:
        """The name two graphs keep when they join, ``into`` being one or none of them.

        None where the machine they are on names them itself, or while a saved
        team comes back.
        """
        service, record = self._service, record_of(self._service)
        teams = [record.team_of(service, graph_id) for graph_id in (one, other)]
        if naming := self._under_way(teams[0] | teams[1]):
            await asyncio.wait(naming)
        homes = [await self._found(graph_id) for team in teams for graph_id in team]
        if len({*homes}) < 2 or record.gathering:
            return None
        leads = {min(team): team for team in teams}
        joined = min(record.team_of(service, into)) if into else ""
        read = self._numbers
        sides = [await self._named(*one, soon=True) for one in leads.items()]
        return Stays(name_that_stays(sides, joined), read)

    async def keep(self, stays: Stays, graph_id: str) -> None:
        """Call the team of ``graph_id`` so; each session remembers its own name.

        What one of them was called since goes before it.
        """
        record = record_of(self._service)
        team = record.team_of(self._service, graph_id)
        since = [
            (self._orders[one].number, one)
            for one in team & self._orders.keys()
            if self._orders[one].number > stays.read and self._orders[one].name
        ]
        named = self._ordered(max(since)[1]) if since else stays.named
        if not named.name:
            return
        order = self._order(team, named.name, named.chosen)
        # One on a machine that is late is called so when it answers.
        await ask_each(
            (one, record.late.ask(self._home(one), self._lend(named, one, team, order)))
            for one in sorted(team)
        )

    async def _lend(
        self, stays: Named, graph_id: str, team: Collection[str], order: "_Order"
    ) -> None:
        async with self._carrying_out(graph_id, order) as is_newest:
            if not is_newest:
                return
            now = await self._named(graph_id, team)
            if (now.name, now.chosen) == (stays.name, stays.chosen):
                return
            source = stays.graph_id if stays.graph_id in {*team} - {graph_id} else ""
            given = {"name": stays.name, "chosen": stays.chosen, "source": source}
            await self._tell(graph_id, "sessions.lend_name", **given)

    def _order(
        self, graph_ids: Collection[str], name: str = "", chosen: bool = False
    ) -> "_Order":
        """The newest order for these graphs; an earlier one is not carried out any
        more."""
        self._numbers += 1
        order = _Order(self._numbers, name, chosen)
        for graph_id in graph_ids:
            self._orders[graph_id] = order
        return order

    def _ordered(self, graph_id: str) -> Named:
        order = self._orders[graph_id]
        return Named(graph_id, order.name, order.chosen)

    @asynccontextmanager
    async def _carrying_out(
        self, graph_id: str, order: "_Order"
    ) -> AsyncIterator[bool]:
        """Tell a machine what a session is called, one order after the other; whether
        this one still is the newest."""
        lock = self._telling.setdefault(graph_id, asyncio.Lock())
        async with lock:
            try:
                yield self._orders.get(graph_id) is order
            finally:
                order.done_for.add(graph_id)
                late = record_of(self._service).late
                late.outdate(self._home(graph_id), ("name", graph_id))

    @asynccontextmanager
    async def calling(self, graph_id: str) -> AsyncIterator[None]:
        """While a person calls ``graph_id`` something: no earlier name comes after it,
        unless that fails."""
        earlier = self._orders.get(graph_id)
        order = self._order([graph_id])
        async with self._carrying_out(graph_id, order):
            try:
                yield
            except BaseException:
                if earlier is not None and self._orders.get(graph_id) is order:
                    self._orders[graph_id] = earlier
                raise

    async def give(self, graph_id: str, name: str) -> None:
        """Call the rest of the team ``name`` too, which a person called ``graph_id``.

        A part whose machine is away has it in its copy here.
        """
        team = record_of(self._service).team_of(self._service, graph_id)
        given = {"name": name, "chosen": True, "source": ""}
        order = self._order(team, name, chosen=True)
        order.done_for.add(graph_id)
        for one in sorted(team - {graph_id}):
            async with self._carrying_out(one, order) as is_newest:
                if is_newest and not await self._tell(
                    one, "sessions.lend_name", **given
                ):
                    await self._name_copy(one, name)

    async def came_back(self, graph_ids: Iterable[str]) -> None:
        """Call sessions whose machine is there again as their team is called now."""
        back = set(graph_ids)
        for graph_id in sorted(back):
            team = record_of(self._service).team_of(self._service, graph_id)
            stayed = [one for one in sorted(team - back) if self._home(one)]
            if stayed:
                await self._keep_that_of(stayed[0], team, graph_id)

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
        here = teams.keys() | graph_homes(self._service).keys()
        for one in [one for one in self._orders if one not in here]:
            if one in self._orders[one].done_for and not self._home(one):
                del self._orders[one]
        if self._apart and (self._task is None or self._task.done()):
            try:
                self._task = asyncio.get_running_loop().create_task(self._part())
            except RuntimeError:
                return

    async def _part(self) -> None:
        # A change under way moves links one after the other.
        async with self._service._cluster_lock():
            apart, self._apart = self._apart, set()
        teams = {self._teams.get(one, frozenset({one})) for one in apart}
        for team in teams:
            # Each by itself, and other changes of teams go on: one may be on a machine
            # that answers late.
            again = self._name_again(team, apart & team, self._under_way(team))
            naming = asyncio.create_task(again)
            self._naming[naming] = team
            naming.add_done_callback(self._naming.pop)

    async def _name_again(
        self,
        team: frozenset[str],
        apart: Collection[str],
        earlier: Collection[asyncio.Task[None]],
    ) -> None:
        """Give back the names of graphs that lost somebody, and call the rest of their
        team as its first one."""
        if earlier:
            await asyncio.wait(earlier)
        for graph_id in sorted(apart):
            await self._own_name(graph_id)
        if len(team) > 1:
            await self._keep_that_of(min(team), team, min(team))

    async def _keep_that_of(
        self, lead: str, team: Collection[str], graph_id: str
    ) -> None:
        """Call the team of ``graph_id`` as ``lead`` is called now."""
        read = self._numbers
        await self.keep(Stays(await self._named(lead, team), read), graph_id)

    def _under_way(self, graph_ids: Collection[str]) -> list[asyncio.Task[None]]:
        return [task for task, team in self._naming.items() if team & set(graph_ids)]

    async def _own_name(self, graph_id: str) -> None:
        service, record = self._service, record_of(self._service)
        away = {graph for _node, graph in record.away.values()}
        others = {place[0] for place in places(service)} | away
        others -= record.team_of(service, graph_id)
        ended = {g for g in record.went_on if successor(record.went_on, g) in others}
        if self._home(graph_id):
            apart = sorted(others | ended)
            async with self._carrying_out(graph_id, self._order([graph_id])) as newest:
                if newest:
                    await self._tell(graph_id, "sessions.own_name", apart_from=apart)

    async def _found(self, graph_id: str) -> str:
        """The connected machine of a graph, also of one that has just begun."""
        if not self._home(graph_id):
            await list_until(self._service, lambda _: bool(self._home(graph_id)))
        return self._home(graph_id)

    def _home(self, graph_id: str) -> str:
        """The connected machine of a graph, empty for none."""
        if is_here(self._service, graph_id=graph_id):
            return HOST_NODE
        return graph_homes(self._service).get(graph_id, "")

    async def _named(
        self, lead: str, team: Collection[str], *, soon: bool = False
    ) -> Named:
        """What a team is called by its first session; ``soon``, a late machine says
        what it said last, and before it said any the copy of the session does. A name
        that its machine is being told counts already."""
        if soon:
            fact = await self._fact_soon(lead) or await self._fact_of_copy(lead)
        else:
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

    async def _fact_soon(self, graph_id: str) -> dict[str, Any] | None:
        order = self._orders.get(graph_id)
        if order is not None and order.name and graph_id not in order.done_for:
            return {"name": order.name, "chosen": order.chosen}
        node = await self._found(graph_id)
        ask = partial(self._ask, graph_id, "sessions.name_fact")
        ((_node, fact),) = await ask_soon(
            self._service, [(node, ("name", graph_id), ask)]
        )
        if not isinstance(fact, BaseException):
            return fact
        # It has not said it since it was told.
        if order is not None and order.name:
            return {"name": order.name, "chosen": order.chosen}
        return None

    async def _fact_of_copy(self, graph_id: str) -> dict[str, Any]:
        mirror = getattr(self._service, "mirror", None)
        if mirror is None or not (path := mirror.path_of(graph_id)).exists():
            return {}
        keys = (*NAME_KEYS, "agents", "terrarium_name", "created_at")
        meta = await asyncio.to_thread(read_session_meta, path, keys=keys)
        created = meta.get("created_at") or ""
        return {"name": meta.get("name"), "chosen": is_chosen(meta), "created": created}

    async def _tell(self, graph_id: str, operation: str, **args: Any) -> str:
        """The name the session has after that, empty when its machine did not say."""
        name = await self._ask(graph_id, operation, **args)
        meta = meta_for(self._service).get(graph_id)
        if name and meta is not None:
            meta["name"] = name
        return name or ""

    async def _name_copy(self, graph_id: str, name: str) -> None:
        mirror = getattr(self._service, "mirror", None)
        if mirror is None or not mirror.path_of(graph_id).exists():
            return
        try:
            store = mirror.store_for(graph_id)
            await set_title(store, name)
            await reindex(store)
        except Exception as exc:  # noqa: BLE001 - the rest of the team has the name
            logger.warning("a copy is not named", session_id=graph_id, error=str(exc))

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
