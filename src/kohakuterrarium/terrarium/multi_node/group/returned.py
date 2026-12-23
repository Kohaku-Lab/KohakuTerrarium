"""Take in what a machine joined and parted by itself while it was away.

Its creatures go on without the host. The teams they were in are settled once the
machine has listed them again.
"""

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from kohakuterrarium.terrarium.graph.part import part_from_infos
from kohakuterrarium.terrarium.multi_node.group.joined import joined_graph
from kohakuterrarium.terrarium.multi_node.group.parts import gather_parts, last_known
from kohakuterrarium.terrarium.multi_node.group.settle import Part, as_known, settle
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
    listed: list[Part]
    parts: list[Part]


class ReturnedMachines:
    """The teams to settle of machines that are back."""

    def __init__(self, service: "MultiNodeTerrariumService") -> None:
        self._service = service
        self._teams: list[_Team] = []

    def compare(self) -> None:
        """Forget the teams of machines that are back and changed nothing."""
        self._teams = [
            team
            for team in self._teams
            if team.machine not in self._service._remotes
            or any(self._is_other(team.machine, listed) for listed in team.listed)
        ]

    def _is_other(self, node: str, listed: Part) -> bool:
        """Whether a machine changed a graph; one that ended with its process waits."""
        graph_id = listed["graph_id"]
        if (node, graph_id) in self._service._record.awaited:
            return False
        return last_known(self._service, node, graph_id) != listed

    def is_due(self) -> bool:
        """Whether there is a team to settle now."""
        return any(map(self._can_settle, self._teams))

    def _can_settle(self, team: _Team) -> bool:
        """Not while its machine is away, or a resume may move one of its graphs."""
        service = self._service
        return team.machine in service._remotes and not any(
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
                known = _Team(node, graph_ids, [], [])
                teams.append(known)
            known.listed.append(before)
            known.parts.append(part)
        self._teams += teams

    async def settle(self) -> None:
        """Let the links and subscriptions of these teams follow."""
        service = self._service
        async with service._cluster_lock():
            teams = [one for one in self._teams if self._can_settle(one)]
            self._teams = [one for one in self._teams if one not in teams]
            now = {
                one.creature_id: one.graph_id for one in await service.list_creatures()
            }
            for met, changed in _joined(teams, now):
                old, held = [], {}
                for team in met:
                    own = {part["graph_id"] for part in team.parts}
                    others = await _parts_of(service, team.graph_ids - own)
                    old += [*team.parts, *others]
                    held |= joined_graph([*team.parts, *others]).member_groups
                _warn((await settle(service, old, changed, held)).failures)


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
        members = {c["creature_id"] for part in team.parts for c in part["creatures"]}
        met, graphs = [team], {now[one] for one in members if one in now}
        for other in [one for one in found if one[1] & graphs]:
            found.remove(other)
            met, graphs = [*other[0], *met], graphs | other[1]
        found.append((met, graphs))
    return found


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
