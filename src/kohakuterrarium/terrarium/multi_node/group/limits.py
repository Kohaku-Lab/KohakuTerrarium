"""The spawn limits of a line whose creatures run on several machines."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.graph.ownership import descendants
from kohakuterrarium.terrarium.multi_node.away.line_limits import LineLimits
from kohakuterrarium.terrarium.multi_node.group.parts import is_there
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)


async def spread_limits(
    service: "MultiNodeTerrariumService", creature_id: str, limits: Mapping[str, Any]
) -> None:
    """Give the ``first`` and ``ratio`` a creature has now to its line elsewhere.

    Each machine passes them on within a graph. One that is out of reach takes them
    when it is back.
    """
    rule = {key: limits[key] for key in ("first", "ratio") if key in limits}
    home = service.home_of(creature_id)
    if not rule or home is None:
        return
    waiting = record_of(service).line_limits
    waiting.drop(creature_id, set(rule))
    parts, gctx = await service.group._joined(home, creature_id)
    there = {part["graph_id"] for part in parts if is_there(part)}
    members, line = gctx.engine._creatures, {creature_id}
    for below in descendants(gctx.graph, creature_id):
        one = members[below]
        if one.is_privileged or one.parent_creature_id not in line:
            continue
        line.add(below)
        if one.graph_id == members[one.parent_creature_id].graph_id:
            continue
        waiting.drop(below, set(rule))
        if one.graph_id not in there or not await _give(service, below, rule):
            ids = frozenset(one.former_ids)
            waiting.wait(LineLimits(one.graph_id, below, ids, rule))


async def give_waiting_limits(service: "MultiNodeTerrariumService") -> None:
    """Give the values that wait to the creatures that run again."""
    waiting = record_of(service).line_limits
    if not waiting:
        return
    listed = await service.list_creatures()
    for note in waiting.of(graph_homes(service)):
        found = next((one for one in listed if note.is_it(one)), None)
        if (
            found is None
            or found.is_privileged
            or await _give(service, found.creature_id, note.rule)
        ):
            waiting.settle(note)


async def _give(
    service: "MultiNodeTerrariumService", creature_id: str, rule: Mapping[str, Any]
) -> bool:
    node = service.home_of(creature_id)
    if node is None:
        return False
    try:
        await service.service_for(node).set_spawn_budget(creature_id, **rule)
    except Exception as exc:  # noqa: BLE001 - it is tried after the next list
        logger.warning(
            "spawn limits not taken", creature_id=creature_id, error=str(exc)
        )
        return False
    return True


__all__ = ["give_waiting_limits", "spread_limits"]
