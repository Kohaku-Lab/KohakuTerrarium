"""Take in what a machine joined and parted by itself while it was away.

Its creatures go on without the host. The teams they were in are settled once the
machine has listed them again.
"""

from collections.abc import Collection, Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from kohakuterrarium.terrarium.graph.part import part_from_infos
from kohakuterrarium.terrarium.multi_node.channels.hearing import stop_hearing
from kohakuterrarium.terrarium.multi_node.group.joined import joined_graph
from kohakuterrarium.terrarium.multi_node.group.parts import gather_parts, last_known
from kohakuterrarium.terrarium.multi_node.group.settle import Part, as_known, settle
from kohakuterrarium.terrarium.multi_node.names import graph_homes
from kohakuterrarium.terrarium.multi_node.record import is_being_resumed
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)


@dataclass
class _Team:
    """A team as it was: the graphs in it, and those of the returned machine, as it
    listed them and with every channel they are known to use.
    """

    machine: str
    graph_ids: set[str]
    listed: list[Part] = field(default_factory=list)
    parts: list[Part] = field(default_factory=list)
    # What ended with the machine's process: creatures whose sessions were not resumed.
    waiting: set[str] = field(default_factory=set)
    is_new: bool = True
    changed: bool = False


class ReturnedMachines:
    """The teams to settle of machines that are back.

    One whose process ended does not run its sessions yet. What it changed before that
    shows with each session that is resumed, so its teams are kept until all are.
    """

    def __init__(self, service: "MultiNodeTerrariumService") -> None:
        self._service = service
        self._teams: list[_Team] = []

    def compare(self) -> None:
        """See what changed with the last lists, and forget the teams that are done."""
        there = [one for one in self._teams if one.machine in self._service._remotes]
        for team in there:
            self._look_at(team)
        self._teams = [
            one for one in self._teams if one not in there or one.changed or one.waiting
        ]

    def _look_at(self, team: _Team) -> None:
        service, node = self._service, team.machine
        awaited, runs = service._record.awaited, self._running_on(node)
        if team.is_new:
            team.is_new = False
            if any((node, listed["graph_id"]) in awaited for listed in team.listed):
                team.waiting = {one for part in team.listed for one in _members(part)}
            else:
                team.changed = any(
                    last_known(service, node, listed["graph_id"]) != listed
                    for listed in team.listed
                )
        for listed in team.listed:
            for back in _members(listed) & team.waiting & runs.keys():
                team.waiting.discard(back)
                team.changed |= last_known(service, node, runs[back]) != listed

    def _running_on(self, node: str) -> dict[str, str]:
        """The creatures a machine listed last, each with its graph."""
        listed = self._service._record.creatures.get(node, ())
        return {one.creature_id: one.graph_id for one in listed}

    def is_due(self) -> bool:
        """Whether there is a team to settle now."""
        return any(map(self._can_settle, self._teams))

    def _can_settle(self, team: _Team) -> bool:
        """Not while its machine is away, or a resume may move one of its graphs."""
        service = self._service
        there = team.changed and team.machine in service._remotes
        return there and not any(
            is_being_resumed(service, graph_id) for graph_id in team.graph_ids
        )

    def note(self, node: str) -> None:
        """Keep the teams of a machine as they were, before its new list is taken in."""
        service, record = self._service, self._service._record
        places = {end for link in record.links for end in link}
        listed = [
            last_known(service, node, graph_id)
            for machine, graph_id in sorted(places)
            if machine == node
        ]
        silent = as_known(service, [{**part, "silent": True} for part in listed])
        teams: list[_Team] = []
        for before, part in zip(listed, silent):
            graph_ids = record.team_of(service, part["graph_id"])
            known = next((one for one in teams if one.graph_ids == graph_ids), None)
            if known is None:
                known = _Team(node, graph_ids)
                teams.append(known)
            known.listed.append(before)
            known.parts.append(part)
        self._teams += teams

    async def settle(self) -> None:
        """Let the links and subscriptions of these teams follow."""
        service = self._service
        async with service._cluster_lock():
            homes = graph_homes(service)
            machines = {one.machine for one in self._teams}
            machines |= {homes.get(g) for one in self._teams for g in one.graph_ids}
            listed = await service.list_creatures(nodes=machines)
            now = {one.creature_id: one.graph_id for one in listed}
            teams = [one for one in self._teams if self._can_settle(one)]
            for team in teams:
                team.changed = False
                self._await_no_more(team)
            for met, changed in _joined(teams, now):
                old, held = [], {}
                for team in met:
                    own = {part["graph_id"] for part in team.parts}
                    others = await _parts_of(service, team.graph_ids - own)
                    old += [*team.parts, *others]
                    held |= joined_graph([*team.parts, *others]).member_groups
                _warn((await settle(service, old, changed, held)).failures)

    def _await_no_more(self, team: _Team) -> None:
        """A graph whose creatures all run in others now is not resumed any more.

        What it would have heard, those are to hear.
        """
        service, record = self._service, self._service._record
        runs = self._running_on(team.machine)
        for listed in team.listed:
            members = _members(listed)
            place = (team.machine, listed["graph_id"])
            if place not in record.awaited or not members or members - runs.keys():
                continue
            record.awaited.discard(place)
            record.returns.settle([place])
            for bridge in [one for one in record.unheard if one.hearer == place]:
                record.unheard.discard(bridge)
                stop_hearing(service, bridge.subscription, place[1])


async def settle_told(
    service: "MultiNodeTerrariumService", graph_ids: Iterable[str]
) -> None:
    """Let the teams of these graphs follow what their machines tell of themselves."""
    left = set(graph_ids)
    while left:
        team = service._record.team_of(service, left.pop())
        left -= team
        if len(team) < 2:
            continue
        async with service._cluster_lock():
            old = await _parts_of(service, team)
            _warn((await settle(service, old, (), held={})).failures)


def _joined(
    teams: Iterable[_Team], now: dict[str, str]
) -> list[tuple[list[_Team], set[str]]]:
    """The teams that have a graph in common now, with the graphs of their creatures."""
    found: list[tuple[list[_Team], set[str]]] = []
    for team in teams:
        members = {one for part in team.parts for one in _members(part)}
        met, graphs = [team], {now[one] for one in members if one in now}
        for other in [one for one in found if one[1] & graphs]:
            found.remove(other)
            met, graphs = [*other[0], *met], graphs | other[1]
        found.append((met, graphs))
    return found


def _members(part: Part) -> set[str]:
    return {one["creature_id"] for one in part["creatures"]}


async def _parts_of(
    service: "MultiNodeTerrariumService", graph_ids: Collection[str]
) -> list[Part]:
    """The parts of a team, those included that nobody runs at the moment."""
    parts = await gather_parts(service, graph_ids)
    missing = set(graph_ids) - {part["graph_id"] for part in parts}
    links = {*service._cluster_links, *service._record.links}
    for machine, graph_id in {end for link in links for end in link}:
        if graph_id in missing:
            empty = part_from_infos(graph_id, ())
            parts.append({**empty, "machine": machine, "silent": True})
    return as_known(service, parts)


def _warn(failures: Iterable[str]) -> None:
    for failure in failures:
        logger.warning("a channel between machines is not heard", reason=failure)


__all__ = ["ReturnedMachines", "settle_told"]
