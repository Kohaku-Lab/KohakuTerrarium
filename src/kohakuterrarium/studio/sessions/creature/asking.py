"""Whether a creature asks before it changes something, wherever it runs."""

import asyncio
from typing import Any

from kohakuterrarium.studio.node import operations
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.service.service import TerrariumService

operations.load()


async def asking_of(service: TerrariumService, creature_id: str) -> dict[str, Any]:
    """``asks`` (None for a creature that cannot), ``whose`` choice that is (``here``,
    ``settings`` or ``start``) and what ``settings`` say."""
    settings = await asyncio.to_thread(approvals.for_one)
    args = {"creature_id": creature_id, "settings": settings}
    try:
        return await service.node_call("approvals.of_one", args, creature=creature_id)
    except NodeOperationError:
        # an older KT on its machine
        return {"asks": None, "whose": "", "settings": settings["ask"]}


async def choose_asking(
    service: TerrariumService, creature_id: str, choice: str
) -> dict[str, Any]:
    """Have it ``ask``, go ahead (``free``) or do as ``settings`` say, for good."""
    settings = await asyncio.to_thread(approvals.for_one)
    return await service.node_call(
        "approvals.choose_for_one",
        {"creature_id": creature_id, "choice": choice, "settings": settings},
        creature=creature_id,
    )


__all__ = ["asking_of", "choose_asking"]
