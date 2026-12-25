"""Telling the creator of a creature whose first task a restart of KT cut off.

It starts no turn: the note waits for the creator and is read with its next one.
"""

import asyncio
from typing import Any

from kohakuterrarium.session.history.inbound import JOBS_LOST
from kohakuterrarium.terrarium.spawn.answer import note_told, stands_still
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

CUT_OFF = (
    "[Note: KT restarted before {name}, a creature of yours, had answered you. Its "
    "first task was cut off there and stands still. It goes on when you write to it "
    "or when the user has it go on.]"
)
# In the context of an event for another machine: it is a note that starts no turn.
WAITS = "waits_for_turn"

_ahead: set[asyncio.Task] = set()


async def tell_creator(engine: Any, creature: Any) -> None:
    """Leave a note for the creator of ``creature`` if nobody goes on with its task.

    The creator may itself owe an answer that cannot come now; then its own creator is
    told too, and so on.
    """
    creator_id, source = creature.parent_creature_id, creature.creature_id
    if not creator_id or not await stands_still(engine, creature):
        return
    text = CUT_OFF.format(name=creature.name)
    creator = engine._creatures.get(creator_id)
    if creator is None:
        _send(engine, creature, creator_id, text)
        return
    note_told(creature, True)
    leave_note(creator, source, text)
    await tell_creator(engine, creator)


def leave_note(creator: Any, source: str, text: str) -> None:
    """Have ``creator`` read ``text`` about ``source`` with whatever it reads next."""
    creator.agent.add_slip(
        text, source=JOBS_LOST, key=source, lasting=True, any_branch=True
    )


def go_up(engine: Any, creature: Any) -> None:
    """Tell the creator of ``creature`` in a task of its own, if that is due."""
    task = asyncio.create_task(_tell(engine, creature))
    _ahead.add(task)
    task.add_done_callback(_ahead.discard)


async def _tell(engine: Any, creature: Any) -> None:
    try:
        await tell_creator(engine, creature)
    except Exception as exc:  # noqa: BLE001 - nobody waits for this
        logger.warning(
            "A creator was not told of a task that was cut off",
            creature=creature.name,
            error=str(exc),
        )


def _send(engine: Any, creature: Any, creator_id: str, text: str) -> None:
    """Send the note to a creator on another machine."""
    wires = getattr(engine, "_output_wire_adapter", None)
    graph_id = creature.graph_id
    if wires is None or wires.peer_for_target(creator_id, graph_id=graph_id) is None:
        logger.warning(
            "The creator of a creature whose task was cut off is not known here",
            creature=creature.name,
        )
        return
    note_told(creature, True)
    event = {
        "type": "creature_output",
        "content": text,
        "context": {"source": creature.creature_id, WAITS: True},
    }
    sent = wires.forward_event(
        target_name=creator_id,
        event=event,
        source_creature_id=creature.creature_id,
        source_graph_id=graph_id,
    )
    task = asyncio.create_task(sent)
    _ahead.add(task)
    task.add_done_callback(_ahead.discard)


__all__ = ["CUT_OFF", "WAITS", "go_up", "leave_note", "tell_creator"]
