"""Join teams again from what their workers know of them.

A host that was restarted remembers no team. Each worker still knows which channels
it shares with graphs on other nodes, so one worker is enough to learn of a link, and
the record joins the team when all its members run.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.multi_node.names import is_here
from kohakuterrarium.terrarium.multi_node.record import HOST_NODE, Link, record_of
from kohakuterrarium.terrarium.multi_node.replication import local_broadcast_adapter
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)


@dataclass(frozen=True)
class Bridge:
    """A channel that the graph ``hearer`` hears of the graph ``sender``."""

    hearer: tuple[str, str]
    sender: tuple[str, str]
    channel: str

    @property
    def link(self) -> Link:
        return frozenset({self.hearer, self.sender})

    @property
    def subscription(self) -> tuple[str, str, str, str]:
        return (self.hearer[0], *self.sender, self.channel)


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
        if bridge.subscription not in service._cross_subs:
            record.subscriptions.setdefault(bridge.subscription, 1)
        if HOST_NODE in (bridge.hearer[0], bridge.sender[0]):
            record.unheard.add(bridge)
    for link, names in channels.items():
        if link not in service._cluster_links:
            record.links[link] = max(record.links.get(link, 0), len(names))
    if channels:
        await hear_again(service)
        await service.list_creatures()


async def hear_again(service: "MultiNodeTerrariumService") -> None:
    """Pass channels on again between workers and the graphs that run here now.

    What the graphs of this computer heard, and who heard them, ends with the process.
    """
    waiting = record_of(service).unheard
    adapter = await local_broadcast_adapter(service) if waiting else None
    if adapter is None:
        return
    for bridge in list(waiting):
        ends = (bridge.hearer, bridge.sender)
        nodes = [node for node, _graph in ends if node != HOST_NODE]
        here = [graph for node, graph in ends if node == HOST_NODE]
        if not all(is_here(service, graph_id=graph) for graph in here):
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


__all__ = ["Bridge", "hear_again", "learn_bridges"]
