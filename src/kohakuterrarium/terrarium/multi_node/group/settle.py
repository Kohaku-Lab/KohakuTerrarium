"""Keep the host's links between the parts of a graph true to the graph.

A machine splits or drops its own part by itself. The links between the parts and
the channel subscriptions of the machines follow here.
"""

from collections.abc import Awaitable, Callable, Collection, Iterable
from dataclasses import dataclass, field
from itertools import combinations, permutations
from typing import TYPE_CHECKING, Any, TypeVar

from kohakuterrarium.terrarium.graph.topology import find_components
from kohakuterrarium.terrarium.multi_node.channels.hearing import (
    hearing,
    note_hearing,
    stop_hearing,
)
from kohakuterrarium.terrarium.multi_node.channels.replication import (
    forget_graphs,
    record_cluster_link,
    subscribe,
    unsubscribe,
)
from kohakuterrarium.terrarium.multi_node.group.joined import joined_graph
from kohakuterrarium.terrarium.multi_node.group.parts import gather_parts, is_there
from kohakuterrarium.terrarium.multi_node.soon import list_now
from kohakuterrarium.terrarium.multi_node.record import (
    HOST_NODE,
    Bridge,
    Subscription,
    teams_changed,
)
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)

Part = dict[str, Any]
# Stands for the creatures of a graph whose machine never listed them.
_SOMEBODY = {"parent_id": None, "is_guest": False, "former_ids": ()}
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
    service: "MultiNodeTerrariumService",
    old: Collection[Part],
    changed: Iterable[str],
    held: dict[str, str] | None = None,
    needed: Collection[str] | None = None,
) -> Settled:
    """Adjust links and subscriptions after a change.

    ``old`` are the parts before it, ``changed`` the graph ids it left on the
    machines where it happened. ``held`` are the member groups from before it, when
    ``old`` was not one team. ``needed`` is as for :func:`gather_parts`.
    """
    old = as_known(service, old)
    held = joined_graph(old).member_groups if held is None else held
    before = {part["graph_id"]: part for part in old}
    known = before.keys()
    parts = [
        part if is_there(part) else _as_before(part, before.get(part["graph_id"]))
        for part in await gather_parts(service, known | set(changed), needed=needed)
    ]
    found = {part["graph_id"] for part in parts}
    parts += [
        part
        for part in old
        if part["graph_id"] not in found and _may_run_again(service, part)
    ]
    settled = Settled(_groups(parts, held))
    _cut_links(service, settled)
    # First, so that what waits for a machine goes on by the new graph ids.
    for group in settled.groups:
        settled.failures += await _join(service, group)
    await _drop_subscriptions(service, old, settled)
    gone = known - {part["graph_id"] for part in parts}
    gone -= service._record.removed_creatures.graphs()
    forget_graphs(service, gone)
    # Whoever still knows such a part by its id is led to the rest of the team.
    left = max(settled.groups, key=len, default=[])
    if there := [part["graph_id"] for part in left if is_there(part)]:
        for graph_id in gone:
            service._record.went_on.setdefault(graph_id, min(there))
    return settled


async def change_and_settle(
    service: "MultiNodeTerrariumService",
    creature_ids: Collection[str],
    change: Callable[[], Awaitable[T]],
) -> T:
    """Carry out a change of the teams of ``creature_ids`` on their machines.

    The links between the machines follow when it splits or merges their graphs. The
    machines of those creatures are waited for; others are taken as known when late.
    """
    if not (service._cluster_links or service._record.links):
        return await change()
    old = await _teams_of(service, creature_ids)
    machines = {part["machine"] for part in old}
    if len(machines) < 2:
        return await change()
    done = await change()
    members = {c["creature_id"] for part in old for c in part["creatures"]}
    needed = _machines_of(service, creature_ids)
    listed = await list_now(service, machines, needed)
    changed = {one.graph_id for one in listed if one.creature_id in members}
    for failure in (await settle(service, old, changed, needed=needed)).failures:
        logger.warning("a channel between machines is not heard", reason=failure)
    return done


async def heard_by_others(
    service: "MultiNodeTerrariumService", creature_ids: Collection[str]
) -> set[str]:
    """The channels that others of the teams of ``creature_ids`` listen to.

    One on a machine that is away or silent listens to what is known from before.
    """
    if not (service._cluster_links or service._record.links):
        return set()
    return {
        channel["name"]
        for part in await _teams_of(service, creature_ids)
        for channel in part["channels"]
        if set(channel["listeners"]) - set(creature_ids)
    }


async def _teams_of(
    service: "MultiNodeTerrariumService", creature_ids: Collection[str]
) -> list[Part]:
    """The parts of every graph that these creatures are in."""
    graphs: set[str] = set()
    for creature_id in creature_ids:
        info = await service.get_creature_info(creature_id)
        if info is not None:
            graphs |= service._record.team_of(service, info.graph_id)
    needed = _machines_of(service, creature_ids)
    return as_known(service, await gather_parts(service, graphs, needed=needed))


def _machines_of(
    service: "MultiNodeTerrariumService", creature_ids: Collection[str]
) -> set[str]:
    return {home for one in creature_ids if (home := service.home_of(one))}


async def join_channels(
    service: "MultiNodeTerrariumService",
    graph_ids: Iterable[str],
    needed: Collection[str] | None = None,
) -> None:
    """Have the parts of one team hear each other on the channels they share.

    ``needed`` is as for :func:`gather_parts`; one that is late hears the others, and
    they it, once it answers.
    """
    parts = await gather_parts(service, graph_ids, needed=needed)
    for failure in await _join(service, parts):
        logger.warning("a channel of a team is not heard", reason=failure)


async def _join(service: "MultiNodeTerrariumService", group: list[Part]) -> list[str]:
    """Link the parts of a team by the channels they share; what could not be done.

    A part that does not answer now hears the others, and they it, once it is back.
    """
    failures = []
    for one, other in combinations(group, 2):
        _link(service, one, other)
    for hearer, sender in permutations(group, 2):
        if is_there(hearer) and is_there(sender):
            failures += await _hear(service, hearer, sender, group)
        else:
            _hear_later(service, hearer, sender)
    return failures


def as_known(
    service: "MultiNodeTerrariumService", parts: Collection[Part]
) -> list[Part]:
    """The parts, those that do not answer with the channels they are known to share.

    Their machine may have listed its creatures before they used them, or never. Ask
    before a change: the subscriptions of a graph go with it.
    """
    record, silent = service._record, [part for part in parts if not is_there(part)]
    links = {*service._cluster_links, *record.links}
    used = {_place(part): _used(part) for part in silent}
    keys = {**record.subscriptions, **service._cross_subs}
    for (hearer, node, graph_id, channel), graphs in keys.items():
        for place in ((node, graph_id), *((hearer, graph) for graph in graphs)):
            used.get(place, set()).add(channel)
    # Who hears may be known by an earlier id: then the one that is known to use the
    # channel, else each that is linked with the sender.
    known = {(node, channel) for (node, _graph), on in used.items() for channel in on}
    for hearer, node, graph_id, channel in keys:
        for place in used if (hearer, channel) not in known else ():
            if place[0] == hearer and frozenset({place, (node, graph_id)}) in links:
                used[place].add(channel)
    return [_with_channels(p, used.get(_place(p), ())) for p in parts]


def _may_run_again(service: "MultiNodeTerrariumService", part: Part) -> bool:
    """Whether a part that did not run before a change is only waited for."""
    if is_there(part):
        return False
    machine = part["machine"]
    away = machine == HOST_NODE or machine not in service._remotes
    return away or _place(part) in service._record.not_whole


def _as_before(part: Part, before: Part | None) -> Part:
    """A part that does not answer, with the channels that who is left in it used."""
    if before is None:
        return part
    # Without creatures the graph's own id stands for them (_with_channels).
    left = {one["creature_id"] for one in part["creatures"]} or {part["graph_id"]}
    names = {
        channel["name"]
        for channel in before["channels"]
        if left & {*channel["listeners"], *channel["senders"]}
    }
    return _with_channels(part, names)


def _with_channels(part: Part, names: Collection[str]) -> Part:
    more = sorted(set(names) - _used(part))
    if not more:
        return part
    creatures = part["creatures"] or [{**_SOMEBODY, "creature_id": part["graph_id"]}]
    one = [creatures[0]["creature_id"]]
    channels = [{"name": name, "listeners": one, "senders": one} for name in more]
    return {**part, "creatures": creatures, "channels": [*part["channels"], *channels]}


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
    before = {part["graph_id"] for part in old}
    for key in {**service._record.subscriptions, **service._cross_subs}:
        hearer, _sender, graph_id, channel = key
        if graph_id not in before:
            continue
        group = _group_with(settled, graph_id)
        source = [part for part in group if part["graph_id"] == graph_id]
        hears = [part for part in group if part["machine"] == hearer]
        if _having(source, channel) and _having(hears, channel):
            await _hear_no_more(service, key, _having(hears, channel), settled)
            continue
        stop_hearing(service, key, None)
        targets = [part for part in old if part["machine"] == hearer]
        for target in _having(targets, channel) or targets[:1]:
            await unsubscribe(service, key, target["graph_id"])


async def _hear_no_more(
    service: "MultiNodeTerrariumService",
    key: Subscription,
    hears: Collection[Part],
    settled: Settled,
) -> None:
    """Drop the graphs of a machine that do not hear a channel others there hear.

    The machine follows a graph that merged or split by its old id: that one is only
    forgotten here when the machine cannot be told.
    """
    hear, known = {part["graph_id"] for part in hears}, hearing(service, key)
    if not hear <= known:
        return
    runs = {
        part["graph_id"]
        for group in settled.groups
        for part in group
        if part["machine"] == key[0]
    }
    waiting = {
        one.hearer[1] for one in service._record.unheard if one.subscription == key
    }
    subscribed = hear <= service._cross_subs.get(key, frozenset()) | waiting
    for graph_id in sorted(known - hear):
        if subscribed and (graph_id in runs or not waiting):
            await unsubscribe(service, key, graph_id)
        elif graph_id not in runs:
            stop_hearing(service, key, graph_id)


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
    teams_changed(service)


def _link(service: "MultiNodeTerrariumService", one: Part, other: Part) -> None:
    """Record that two parts on different machines share a channel."""
    link, record = frozenset({_place(one), _place(other)}), service._record
    known = link in service._cluster_links or link in record.links
    if one["machine"] == other["machine"] or known or not _used(one) & _used(other):
        return
    if {one["machine"], other["machine"]} <= set(service._remotes):
        record_cluster_link(service, link)
    else:
        record.links[link] = 1
        teams_changed(service)


async def _hear(
    service: "MultiNodeTerrariumService",
    hearer: Part,
    sender: Part,
    group: Collection[Part],
) -> list[str]:
    """Subscribe a part to each channel both use; what could not be done.

    One that only sends hears the others too: so its machine knows of them.
    """
    if hearer["machine"] == sender["machine"]:
        return []
    failures = []
    for name in sorted(_used(hearer) & _used(sender)):
        others = {
            part["graph_id"]
            for part in _having(group, name)
            if part["machine"] == hearer["machine"] and part is not hearer
        }
        failed = await subscribe(service, _place(hearer), _place(sender), name, others)
        failures += [failed] if failed else []
    return failures


def _hear_later(
    service: "MultiNodeTerrariumService", hearer: Part, sender: Part
) -> None:
    """Note each channel both use, unless the machines pass it on already."""
    if hearer["machine"] == sender["machine"]:
        return
    for name in _used(hearer) & _used(sender):
        bridge = Bridge(_place(hearer), _place(sender), name)
        if hearer["graph_id"] not in hearing(service, bridge.subscription):
            note_hearing(service, bridge.subscription, hearer["graph_id"])
            service._record.unheard.add(bridge)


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


__all__ = [
    "Settled",
    "as_known",
    "change_and_settle",
    "heard_by_others",
    "join_channels",
    "settle",
]
