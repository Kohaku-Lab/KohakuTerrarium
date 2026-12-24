"""Which picture stands for a creature (see ``kohakuterrarium.looks``)."""

from typing import TYPE_CHECKING, Any

import kohakuterrarium.terrarium.graph.checkpoint as _checkpoint
from kohakuterrarium.looks import named, pick
from kohakuterrarium.terrarium.events import EngineEvent, EventKind

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium


def first_look(engine: "Terrarium", creature: Any, graph_id: str) -> str:
    """The look a new creature of a graph starts with: that of its config, else one at random."""
    config = getattr(getattr(creature, "agent", None), "config", None)
    if stated := named(getattr(config, "look", "")):
        return stated
    members = engine._topology.graphs[graph_id].creature_ids
    near, elsewhere = [], []
    for creature_id, other in engine._creatures.items():
        (near if creature_id in members else elsewhere).append(other.look)
    return pick(near, engine.looks_taken(), elsewhere)


def show_look(engine: "Terrarium", creature: Any, look: str) -> None:
    """Show a creature of the engine with another look."""
    if look == creature.look:
        return
    creature.look = look
    engine._emit(
        EngineEvent(
            kind=EventKind.CREATURE_LOOK,
            creature_id=creature.creature_id,
            graph_id=creature.graph_id,
            payload={"look": look},
        )
    )


async def give_look(engine: "Terrarium", creature: Any, look: str) -> None:
    """Show a creature with the look the user chose, and keep it with the session."""
    show_look(engine, creature, look)
    engine.look_chosen(creature.creature_id, look)
    await _checkpoint.checkpoint(engine, creature.graph_id)


__all__ = ["first_look", "give_look", "show_look"]
