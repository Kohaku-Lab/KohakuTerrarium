"""What commands of the creatures of a node left running.

Also of those that are gone, and of those of a KT that has ended.
"""

from typing import Any

from kohakuterrarium.terrarium.service.node.registry import node_op


@node_op("creatures.left_running")
async def left_running(service: Any) -> list[dict[str, Any]]:
    """What still runs, the oldest first: the fields of ``core.jobs.left_running.Left``.

    ``here`` tells whether its creature is still there, ``open`` whether its graph is.
    """
    engine = service.engine
    await engine.left_running.look_earlier()
    for creature in engine.list_creatures():
        engine.left_running.moved(creature.creature_id, creature.graph_id)
    graphs = {graph.graph_id for graph in engine.list_graphs()}
    return [
        {
            **one.to_dict(),
            "here": one.creature_id in engine,
            "open": one.graph_id in graphs,
        }
        for one in engine.left_running.running()
    ]


@node_op("creatures.end_left_running")
async def end_left_running(service: Any, *, left_id: str) -> bool | None:
    """End one by its id; None when it has ended already, False when it does not end."""
    return await service.engine.left_running.end(left_id)
