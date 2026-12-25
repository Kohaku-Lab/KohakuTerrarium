"""Telling the creator of a creature whose first task a restart of KT cut off.

It starts no turn: the note waits for the creator and is read with its next one. When the
creature goes on before that, the note is taken back.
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
# How long one that goes on waits for the word to its creator on another machine.
SEND_SECONDS = 5.0

_ahead: set[asyncio.Task] = set()


async def tell_creator(engine: Any, creature: Any) -> None:
    """Leave a note for the creator of ``creature`` if nobody goes on with its task.

    The creator may itself owe an answer that cannot come now; then its own creator is
    told too, and so on.
    """
    creator_id = creature.parent_creature_id
    if not creator_id or not await stands_still(engine, creature):
        return
    if leave_word(engine, creature, CUT_OFF.format(name=creature.name)):
        note_told(creature, True)
    if (creator := engine._creatures.get(creator_id)) is not None:
        await tell_creator(engine, creator)


def leave_word(engine: Any, creature: Any, text: str) -> bool:
    """Have the creator of ``creature`` read ``text`` with its next turn, wherever it runs.

    Returns whether it is known here.
    """
    creator_id = creature.parent_creature_id
    creator = engine._creatures.get(creator_id)
    if creator is None:
        return _send(engine, creature, creator_id, text) is not None
    leave_note(creator, creature.creature_id, text)
    return True


async def take_back(engine: Any, creature: Any) -> None:
    """``creature`` goes on: nobody above it is to read any more that it stands still."""
    creator_id = creature.parent_creature_id
    if not creator_id or not creature.duty.failure_told:
        return
    note_told(creature, False)
    creator = engine._creatures.get(creator_id)
    if creator is None:
        if (sent := _send(engine, creature, creator_id, "")) is not None:
            await asyncio.wait({sent}, timeout=SEND_SECONDS)
        return
    leave_note(creator, creature.creature_id, "")
    if creator.cut_off is None:
        await take_back(engine, creator)


def leave_note(creator: Any, source: str, text: str) -> None:
    """Have ``creator`` read ``text`` about ``source`` with whatever it reads next.

    Without a text the note that still waits is taken back.
    """
    agent = creator.agent
    if text:
        agent.add_slip(
            text, source=JOBS_LOST, key=source, lasting=True, any_branch=True
        )
    elif (slip := agent.waiting_slip(JOBS_LOST, source)) is not None:
        agent.withdraw_slip(slip.id)


def go_up(engine: Any, creature: Any, stands: bool) -> None:
    """Tell the creator of ``creature`` in a task of its own, if that is due.

    Unless it ``stands`` still now, what its creator was told of it is taken back.
    """
    task = asyncio.create_task(_tell(engine, creature, stands))
    _ahead.add(task)
    task.add_done_callback(_ahead.discard)


async def _tell(engine: Any, creature: Any, stands: bool) -> None:
    try:
        if stands:
            await tell_creator(engine, creature)
        elif creature.cut_off is None:
            await take_back(engine, creature)
    except Exception as exc:  # noqa: BLE001 - nobody waits for this
        logger.warning(
            "A creator was not told of a task that was cut off",
            creature=creature.name,
            error=str(exc),
        )


def _send(
    engine: Any, creature: Any, creator_id: str, text: str
) -> asyncio.Task | None:
    """Send the note to a creator on another machine; None when nobody knows it here."""
    wires = getattr(engine, "_output_wire_adapter", None)
    graph_id = creature.graph_id
    if wires is None or wires.peer_for_target(creator_id, graph_id=graph_id) is None:
        logger.warning(
            "The creator of a creature whose task was cut off is not known here",
            creature=creature.name,
        )
        return None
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
    return task


__all__ = [
    "CUT_OFF",
    "WAITS",
    "go_up",
    "leave_note",
    "leave_word",
    "take_back",
    "tell_creator",
]
