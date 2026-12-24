"""Join teams again from what their workers know of them.

A host that was restarted remembers no team. Each worker still knows which channels
it shares with graphs on other nodes, so one worker is enough to learn of a link, and
the record joins the team when all its members run.
"""

from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.multi_node.group.returned import settle_told
from kohakuterrarium.terrarium.multi_node.hearing import hearing, note_hearing
from kohakuterrarium.terrarium.multi_node.left_behind import carry_out
from kohakuterrarium.terrarium.multi_node.names import is_here
from kohakuterrarium.terrarium.multi_node.record import (
    HOST_NODE,
    Bridge,
    Link,
    record_of,
)
from kohakuterrarium.terrarium.multi_node.replication import (
    local_broadcast_adapter,
    unsubscribe,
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
    for bridge in _read(node_id, told):
        ends = (bridge.hearer, bridge.sender)
        if any(record.saved_owner(graph) not in ("", node) for node, graph in ends):
            continue
        channels.setdefault(bridge.link, set()).add(bridge.channel)
        note_hearing(service, bridge.subscription, bridge.hearer[1])
        if HOST_NODE in (bridge.hearer[0], bridge.sender[0]):
            record.unheard.add(bridge)
    for link, names in channels.items():
        if link not in service._cluster_links:
            record.links[link] = max(record.links.get(link, 0), len(names))
    if channels:
        await hear_again(service)
        await service.list_creatures()
    own = {one.graph_id for one in record.creatures.get(node_id, ())}
    linked = {graph for link in channels for _node, graph in link}
    await settle_told(service, own | linked)


async def hear_again(service: "MultiNodeTerrariumService") -> None:
    """Pass channels on again between graphs that run again and the others.

    What a graph heard, and who heard it, ends with the process it ran in; and one
    that was away knows nothing of a team that changed. Channels and creatures that
    were removed meanwhile go first.
    """
    await carry_out(service)
    record = record_of(service)
    waiting = record.unheard
    adapter = await local_broadcast_adapter(service) if waiting else None
    if adapter is None:
        return
    for bridge in list(waiting):
        ends = (bridge.hearer, bridge.sender)
        nodes = [node for node, _graph in ends if node != HOST_NODE]
        here = [graph for node, graph in ends if node == HOST_NODE]
        if any(record.is_elsewhere(graph, node) for node, graph in ends):
            waiting.discard(bridge)
            continue
        if not all(is_here(service, graph_id=graph) for graph in here):
            continue
        if record.awaited & set(ends):
            continue
        if not set(nodes) <= set(service.connected_nodes()):
            continue
        try:
            await adapter.proxy_subscribe(
                proxy_node=bridge.hearer[0],
                peer_node=bridge.sender[0],
                graph_id=bridge.sender[1],
                channel=bridge.channel,
                target_graph_id=bridge.hearer[1],
            )
        except Exception:
            logger.exception("a channel between nodes is not heard", bridge=str(bridge))
        else:
            waiting.discard(bridge)
            if hearing(service, bridge.subscription):
                note_hearing(service, bridge.subscription, bridge.hearer[1])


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
