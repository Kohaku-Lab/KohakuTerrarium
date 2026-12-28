"""The key that a creature's model uses first, wherever the creature runs."""

from typing import Any

from kohakuterrarium.studio.node import operations
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.service.service import TerrariumService

operations.load()


async def keys_of(service: TerrariumService, creature_id: str) -> dict[str, Any]:
    """``provider``, ``rotate``, ``keys`` (``id``, ``name``, ``state``, ``used``), the
    ``wanted`` id and ``whose`` choice that is."""
    args = {"creature_id": creature_id}
    try:
        return await service.node_call("keys.of_one", args, creature=creature_id)
    except NodeOperationError:
        # an older KT on its machine
        return {"provider": "", "keys": [], "wanted": "", "whose": "nobody"}


async def choose_key(
    service: TerrariumService, creature_id: str, key_id: str
) -> dict[str, Any]:
    """Use this key before the others; "" for the order of the settings."""
    args = {"creature_id": creature_id, "key_id": key_id}
    return await service.node_call("keys.choose_for_one", args, creature=creature_id)


__all__ = ["choose_key", "keys_of"]
