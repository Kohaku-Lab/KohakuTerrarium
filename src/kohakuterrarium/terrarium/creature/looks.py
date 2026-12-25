"""Which picture stands for a creature (see ``kohakuterrarium.looks``)."""

from typing import TYPE_CHECKING, Any

import kohakuterrarium.terrarium.graph.checkpoint as _checkpoint
from kohakuterrarium.looks import named, pick
from kohakuterrarium.terrarium.events import EngineEvent, EventKind

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium


async def no_look_kept(_creature: Any) -> str:
    """What an engine without Studio knows of the looks that are kept."""
    return ""


async def keep_no_look(_creature: Any, _look: str) -> None:
    """What an engine without Studio does with a look that was chosen."""


def _made_of(creature: Any) -> tuple[str, str]:
    """What two creatures of one kind have in common."""
    config = getattr(getattr(creature, "agent", None), "config", None)
    return str(getattr(config, "agent_path", "")), creature.config_ref or ""


def first_look(
    engine: "Terrarium",
    creature: Any,
    graph_id: str,
    offered: str = "",
    kept: str = "",
) -> str:
    """The look a new creature of a graph starts with.

    That of its config, else the one ``kept`` for what it is made of unless another of the
    same kind in its team has it, else the one ``offered`` by the host, else one at random.
    """
    config = getattr(getattr(creature, "agent", None), "config", None)
    if stated := named(getattr(config, "look", "")):
        return stated
    members = engine._topology.graphs[graph_id].creature_ids
    near, elsewhere = map(list, engine.looks_beyond(graph_id))
    for creature_id, other in engine._creatures.items():
        (near if creature_id in members else elsewhere).append(other.look)
    if kept and not any(
        other.look == kept and _made_of(other) == _made_of(creature)
        for creature_id, other in engine._creatures.items()
        if creature_id in members and other is not creature
    ):
        return kept
    return named(offered) or pick(near, engine.looks_taken(), elsewhere)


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


async def wear_look(engine: "Terrarium", creature: Any, look: str) -> None:
    """Show a creature with another look, and keep it with the session."""
    if look != creature.look:
        show_look(engine, creature, look)
        await _checkpoint.checkpoint(engine, creature.graph_id)


async def give_look(engine: "Terrarium", creature: Any, look: str) -> None:
    """Show a creature with the look the user chose, and keep it with the session and with
    what the creature is made of."""
    show_look(engine, creature, look)
    engine.look_chosen(creature.creature_id, look)
    await _checkpoint.checkpoint(engine, creature.graph_id)
    await engine.keep_look(creature, look)


__all__ = [
    "first_look",
    "give_look",
    "keep_no_look",
    "no_look_kept",
    "show_look",
    "wear_look",
]
