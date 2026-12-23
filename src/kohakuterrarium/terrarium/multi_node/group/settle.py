"""Keep the host's links between the parts of a graph true to the graph.

A machine splits or drops its own part by itself. The links between the parts and
the channel subscriptions of the machines follow here.
"""

from collections.abc import Awaitable, Callable, Collection, Iterable
from dataclasses import dataclass, field
from itertools import combinations, permutations
from typing import TYPE_CHECKING, Any, TypeVar

from kohakuterrarium.terrarium.graph.topology import find_components
from kohakuterrarium.terrarium.multi_node.group.joined import joined_graph
from kohakuterrarium.terrarium.multi_node.group.parts import gather_parts, is_there
from kohakuterrarium.terrarium.multi_node.replication import (
    forget_graphs,
    record_cluster_link,
    subscribe,
    unsubscribe,
)
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)

Part = dict[str, Any]
T = TypeVar("T")


@dataclass
class Settled:
    """A graph after a change: its pieces, and the channels that carry nothing."""

    groups: list[list[Part]]
    failures: list[str] = field(default_factory=list)

    @property
    def parts(self) -> list[Part]:
        return [part for group in self.groups for part in group]


async def settle(
    service: "MultiNodeTerrariumService", old: Collection[Part], changed: Iterable[str]
) -> Settled:
    """Adjust links and subscriptions after a change.

    ``old`` are the parts before it, ``changed`` the graph ids it left on the
    machines where it happened.
    """
    known = {part["graph_id"] for part in old}
    parts = await gather_parts(service, known | set(changed))
    settled = Settled(_groups(parts, joined_graph(old).member_groups))
    await _drop_subscriptions(service, old, settled)
    _cut_links(service, settled)
    gone = known - {part["graph_id"] for part in parts}
    forget_graphs(service, gone - service._record.removed_creatures.graphs())
    for group in settled.groups:
        settled.failures += await _join(service, group)
    return settled


async def change_one_machine(
    service: "MultiNodeTerrariumService",
    creature_ids: Collection[str],
    change: Callable[[], Awaitable[T]],
) -> T:
    """Carry out a change between creatures of one machine.

    Links to parts on other machines follow when it splits or merges their graphs.
    """
    if not (service._cluster_links or service._record.links):
        return await change()
    old = await _teams_of(service, creature_ids)
    if len({part["machine"] for part in old}) < 2:
        return await change()
    done = await change()
    members = {c["creature_id"] for part in old for c in part["creatures"]}
    listed = await service.list_creatures()
    changed = {one.graph_id for one in listed if one.creature_id in members}
    for failure in (await settle(service, old, changed)).failures:
        logger.warning("a channel between machines is not heard", reason=failure)
    return done


async def _teams_of(
    service: "MultiNodeTerrariumService", creature_ids: Collection[str]
) -> list[Part]:
    """The parts of every graph that these creatures are in."""
    graphs: set[str] = set()
    for creature_id in creature_ids:
        info = await service.get_creature_info(creature_id)
        if info is not None:
            graphs |= service._record.team_of(service, info.graph_id)
    return await gather_parts(service, graphs)


async def join_channels(
    service: "MultiNodeTerrariumService", graph_ids: Iterable[str]
) -> None:
    """Pass the channels that members of one saved team share between them again."""
    for failure in await _join(service, await gather_parts(service, graph_ids)):
        logger.warning("a channel of a resumed team is not heard", reason=failure)


async def _join(service: "MultiNodeTerrariumService", group: list[Part]) -> list[str]:
    """Link the parts of a team by the channels they share; what could not be done."""
    there, failures = [part for part in group if is_there(part)], []
    for one, other in combinations(there, 2):
        _link(service, one, other)
    for hearer, sender in permutations(there, 2):
        failures += await _hear(service, hearer, sender)
    return failures


def _groups(parts: list[Part], held: dict[str, str]) -> list[list[Part]]:
    """The parts that belong together; one part is always one piece."""
    graph = joined_graph(parts, held)
    part_of = {c["creature_id"]: p["graph_id"] for p in parts for c in p["creatures"]}
    groups: list[set[str]] = []
    for component in find_components(graph):
        ids = {part_of[cid] for cid in component}
        for met in [group for group in groups if group & ids]:
            groups.remove(met)
            ids |= met
        groups.append(ids)
    return [[p for p in parts if p["graph_id"] in ids] for ids in groups]


async def _drop_subscriptions(
    service: "MultiNodeTerrariumService", old: Collection[Part], settled: Settled
) -> None:
    """Drop what a machine hears of a graph that is no longer with its own."""
    before = {part["graph_id"]: part for part in old}
    for key in list(service._cross_subs):
        hearer, _sender, graph_id, channel = key
        if graph_id not in before:
            continue
        group = _group_with(settled, graph_id)
        source = [part for part in group if part["graph_id"] == graph_id]
        hears = [part for part in group if part["machine"] == hearer]
        if _having(source, channel) and _having(hears, channel):
            continue
        targets = [part for part in old if part["machine"] == hearer]
        for target in _having(targets, channel) or targets[:1]:
            await unsubscribe(service, key, target["graph_id"])


def _cut_links(service: "MultiNodeTerrariumService", settled: Settled) -> None:
    """Forget the links between parts that are apart now.

    One of a part that still has to remove a creature is cut once that is done.
    """
    waiting = service._record.removed_creatures.graphs()
    for one, other in combinations(settled.groups, 2):
        apart = {part["graph_id"] for part in one}, {part["graph_id"] for part in other}
        links = {*service._cluster_links, *service._record.links}
        for link in links:
            graphs = {graph_id for _node, graph_id in link}
            if graphs & waiting:
                continue
            if graphs & apart[0] and graphs & apart[1]:
                service._cluster_links.discard(link)
                service._cluster_link_refs.pop(link, None)
                service._record.links.pop(link, None)


def _link(service: "MultiNodeTerrariumService", one: Part, other: Part) -> None:
    """Record that two parts on different machines share a channel."""
    link = frozenset({_place(one), _place(other)})
    if one["machine"] == other["machine"] or link in service._cluster_links:
        return
    if _used(one) & _used(other):
        record_cluster_link(service, link)


async def _hear(
    service: "MultiNodeTerrariumService", hearer: Part, sender: Part
) -> list[str]:
    """Subscribe a part to each channel both use; what could not be done.

    One that only sends hears the others too: so its machine knows of them.
    """
    if hearer["machine"] == sender["machine"]:
        return []
    failures = []
    for name in sorted(_used(hearer) & _used(sender)):
        failed = await subscribe(service, _place(hearer), _place(sender), name)
        failures += [failed] if failed else []
    return failures


def _group_with(settled: Settled, graph_id: str) -> list[Part]:
    for group in settled.groups:
        if any(part["graph_id"] == graph_id for part in group):
            return group
    return []


def _place(part: Part) -> tuple[str, str]:
    return part["machine"], part["graph_id"]


def _used(part: Part) -> set[str]:
    return {c["name"] for c in part["channels"] if c["listeners"] or c["senders"]}


def _having(parts: Iterable[Part], channel: str) -> list[Part]:
    """The parts in which a creature uses the channel."""
    return [part for part in parts if channel in _used(part)]


__all__ = ["Settled", "change_one_machine", "join_channels", "settle"]
