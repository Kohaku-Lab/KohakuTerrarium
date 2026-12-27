"""Make a second creature out of a running one, and take it back."""

import asyncio
from collections.abc import Iterable
from typing import Any

from kohakuterrarium.studio.node.sessions.listed import show_in_lists
from kohakuterrarium.terrarium.budding.asked import BudAsked
from kohakuterrarium.terrarium.budding.bud import (
    bud,
    folder_of,
    name_for,
    refusal,
    why_same_folder,
)
from kohakuterrarium.terrarium.budding.give_back import give_back
from kohakuterrarium.terrarium.service.node.registry import node_op


@node_op("sessions.bud_before")
async def bud_before(
    service: Any, *, creature_id: str, taken: Iterable[str] = ()
) -> dict[str, Any]:
    """What one should know before a creature becomes two.

    ``cannot`` says why it cannot, and ``same_folder`` why the bud has to work in the
    folder of the creature; both are empty where nothing stands against it.
    """
    engine = service.engine
    creature = engine.get_creature(creature_id)
    if why := refusal(creature):
        return {"cannot": why}
    return {
        "cannot": "",
        "name": name_for(engine, creature, also=taken),
        "folder": folder_of(creature),
        "same_folder": await asyncio.to_thread(why_same_folder, engine, creature),
    }


@node_op("sessions.bud", job=True)
async def bud_op(
    service: Any,
    *,
    creature_id: str,
    taken: Iterable[str] = (),
    progress: Any = None,
    **asked: Any,
) -> dict[str, Any]:
    """Make the bud; ``asked`` are fields of :class:`BudAsked`."""
    engine = service.engine
    original = engine.get_creature(creature_id)
    made = await bud(engine, original, BudAsked(**asked, taken=tuple(taken)))
    await show_in_lists(engine, made.graph_id)
    own = made.descent.own
    return {
        "creature_id": made.creature_id,
        "session_id": made.graph_id,
        "name": made.name,
        "bud_of": {"creature_id": original.creature_id, "name": original.name},
        "folder": folder_of(made),
        "branch": own.branch if own is not None else "",
        "carried": own.carried if own is not None else 0,
        "left": own.left if own is not None else 0,
    }


@node_op("sessions.give_back")
async def give_back_op(service: Any, *, creature_id: str) -> dict[str, str]:
    """Have a bud hand what it learned to its original; it is removed after that turn."""
    engine = service.engine
    original = await give_back(engine, engine.get_creature(creature_id))
    return {"creature_id": original.creature_id, "name": original.name}


@node_op("sessions.copies_left")
async def copies_left_op(
    service: Any, *, creature_ids: Iterable[str]
) -> list[dict[str, str]]:
    """The copies of projects that stay of these creatures, which were removed."""
    return service.engine.bud_copies.left_by(creature_ids)
