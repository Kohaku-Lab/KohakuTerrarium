"""What commands of creatures left running, on every machine, and ending it."""

from typing import Any

from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred

# A node of this process offers them once they are loaded.
_load_operations = deferred("kohakuterrarium.studio.node.operations:load")


async def left_running(
    service: TerrariumService, session_id: str
) -> list[dict[str, Any]]:
    """What still runs of the session, and of sessions that are not open any more.

    ``node`` is the machine it runs on. One whose creature left is among it.
    """
    _load_operations()
    told = await service.node_call_each("creatures.left_running", soon=True)
    found = [{**one, "node": node} for node, rows in told.items() for one in rows]
    mine = [one for one in found if one["graph_id"] == session_id or not one["open"]]
    return sorted(mine, key=lambda one: one["since"])


async def end_left_running(
    service: TerrariumService, node: str, left_id: str
) -> bool | None:
    """End one; None when it has ended already, False when it does not end."""
    _load_operations()
    return await service.node_call(
        "creatures.end_left_running", {"left_id": left_id}, node=node
    )


__all__ = ["end_left_running", "left_running"]
