"""Join teams again from what their workers know of them.

A host that was restarted remembers no team. Each worker still knows which channels
it shares with graphs on other nodes, so one worker is enough to learn of a link, and
the record joins the team when all its members run.
"""

from collections.abc import Collection, Iterable, Mapping
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.multi_node.away.left_behind import carry_out
from kohakuterrarium.terrarium.multi_node.channels.hearing import hearing, note_hearing
from kohakuterrarium.terrarium.multi_node.channels.replication import (
    local_broadcast_adapter,
    unsubscribe,
)
from kohakuterrarium.terrarium.multi_node.group.returned import settle_told
from kohakuterrarium.terrarium.multi_node.names import graph_homes, is_here
from kohakuterrarium.terrarium.multi_node.record import (
    HOST_NODE,
    Bridge,
    Link,
    record_of,
)
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)


def _read(node_id: str, told: Iterable[Mapping[str, Any]]) -> list[Bridge]:
    bridges = []
    for one in told:
        own = (node_id, one["graph_id"])
        other = (one["peer"], one["peer_graph_id"])
        ends = (own, other) if one["hears"] else (other, own)
        bridges.append(Bridge(*ends, one["channel"]))
    return bridges


async def learn_bridges(
    service: "MultiNodeTerrariumService",
    node_id: str,
    told: Iterable[Mapping[str, Any]],
) -> None:
    """Take in the channels that ``node_id`` says it shares with other nodes."""
    record = record_of(service)
    channels: dict[Link, set[str]] = {}
    bridges = _read(node_id, told)
    for bridge in bridges:
        ends = (bridge.hearer, bridge.sender)
        if any(record.saved_owner(graph) not in ("", node) for node, graph in ends):
            continue
        channels.setdefault(bridge.link, set()).add(bridge.channel)
        note_hearing(service, bridge.subscription, bridge.hearer[1])
        if HOST_NODE in (bridge.hearer[0], bridge.sender[0]):
            record.unheard.add(bridge)
    unheard = _not_heard(service, node_id, bridges)
    record.unheard |= unheard
    for link, names in channels.items():
        if link not in service._cluster_links:
            record.links[link] = max(record.links.get(link, 0), len(names))
    if channels or unheard:
        await hear_again(service)
        await service.list_creatures()
    own = {one.graph_id for one in record.creatures.get(node_id, ())}
    linked = {graph for link in channels for _node, graph in link}
    await settle_told(service, own | linked)


def _not_heard(
    service: "MultiNodeTerrariumService", node_id: str, told: Collection[Bridge]
) -> set[Bridge]:
    """The known channels that a graph may not hear yet, by what ``node_id`` told.

    The machine that sends still knows who heard it before the process of the other
    one ended; that one tells only what it hears itself.
    """
    record, homes = record_of(service), graph_homes(service)
    known = {
        Bridge((key[0], graph), (key[1], key[2]), key[3])
        for held in (record.subscriptions, service._cross_subs)
        for key, graphs in held.items()
        for graph in graphs
        if node_id in key[:2]
    }
    return {
        one
        for one in known
        if one.hearer in record.not_whole or homes.get(one.hearer[1]) == one.hearer[0]
        if one.hearer[0] != node_id or one not in told
    }


async def hear_again(service: "MultiNodeTerrariumService") -> None:
    """Pass channels on again between graphs that run again and the others.

    What a graph heard, and who heard it, ends with the process it ran in; and one
    that was away knows nothing of a team that changed. Channels and creatures that
    were removed meanwhile go first. The graphs of one machine that hear the same begin
    together, once those of them are back that are just being brought back.
    """
    await carry_out(service)
    record = record_of(service)
    adapter = await local_broadcast_adapter(service) if record.unheard else None
    if adapter is None:
        return
    for bridge in list(record.unheard):
        # Its channel may have been taken away while another was passed on.
        if bridge not in record.unheard:
            continue
        ends = (bridge.hearer, bridge.sender)
        nodes = [node for node, _graph in ends if node != HOST_NODE]
        here = [graph for node, graph in ends if node == HOST_NODE]
        if any(record.is_elsewhere(graph, node) for node, graph in ends):
            record.unheard.discard(bridge)
            continue
        if not all(is_here(service, graph_id=graph) for graph in here):
            continue
        if record.not_whole & set(ends):
            continue
        beside = {
            one.hearer
            for one in record.unheard
            if one.subscription == bridge.subscription and one != bridge
        }
        if any(record.is_rejoining(place) for place in beside):
            continue
        if not set(nodes) <= set(service.connected_nodes()):
            continue
        others = {graph for _node, graph in beside - record.not_whole}
        try:
            await adapter.proxy_subscribe(
                proxy_node=bridge.hearer[0],
                peer_node=bridge.sender[0],
                graph_id=bridge.sender[1],
                channel=bridge.channel,
                target_graph_id=bridge.hearer[1],
                others=others,
            )
        except Exception:
            logger.exception("a channel between nodes is not heard", bridge=str(bridge))
        else:
            await _is_heard(service, bridge, others)


async def _is_heard(
    service: "MultiNodeTerrariumService", bridge: Bridge, others: Collection[str]
) -> None:
    """Know that a channel is passed on, to ``others`` of that machine too.

    What was taken away meanwhile is ended.
    """
    record, key = record_of(service), bridge.subscription
    if bridge in record.unheard:
        record.unheard.discard(bridge)
        if hearing(service, key):
            note_hearing(service, key, bridge.hearer[1])
    waiting = {one.hearer[1] for one in record.unheard if one.subscription == key}
    for graph_id in {bridge.hearer[1], *others} - waiting - hearing(service, key):
        await unsubscribe(service, key, graph_id)


async def end_subscriptions(service: "MultiNodeTerrariumService") -> None:
    """End what machines that were away still hear of graphs of another team now."""
    record = record_of(service)
    for key, target_graph in list(record.unended.items()):
        if not set(key[:2]) <= set(service.connected_nodes()):
            continue
        del record.unended[key]
        if not hearing(service, key):
            await unsubscribe(service, key, target_graph)


__all__ = ["Bridge", "end_subscriptions", "hear_again", "learn_bridges"]
