"""What the host asks of the machines for the group tools of a graph on several."""

from dataclasses import dataclass
from typing import Any

from kohakuterrarium.laboratory.delivery.seen import SeenMessages
from kohakuterrarium.terrarium.graph.part import graph_part
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.tools.deliver import deliver_direct

PART = "group.part"
DELIVER = "group.deliver"

_seen = SeenMessages()


@dataclass(frozen=True)
class RemoteSender:
    """The creature of another machine a message comes from."""

    name: str
    is_guest: bool = False


@node_op(PART)
async def part(
    service: LocalTerrariumService,
    *,
    creature_id: str | None = None,
    graph_id: str | None = None,
) -> dict[str, Any] | None:
    """This machine's part of a graph, or of the graph a creature is in."""
    engine = service.engine
    if creature_id is not None:
        graph_id = engine._topology.creature_to_graph.get(creature_id)
    graph = engine._topology.graphs.get(graph_id or "")
    return graph_part(engine, graph) if graph is not None else None


@node_op(DELIVER)
async def deliver(
    service: LocalTerrariumService,
    *,
    creature_id: str,
    sender: str,
    from_guest: bool,
    message: Any,
    message_id: str,
) -> str:
    """Give a ``group_send`` message to a creature here; why not, or empty.

    One that is sent again counts once.
    """
    key = (creature_id, message_id)
    if key in _seen:
        return ""
    target = service.engine.get_creature(creature_id)
    if not target.is_running:
        return f"target {target.name!r} is not running"
    with _seen.taking(key):
        source = RemoteSender(sender, from_guest)
        deliver_direct(source, target, message, "group_send", other_machine=True)
    return ""


__all__ = ["DELIVER", "PART", "RemoteSender"]
