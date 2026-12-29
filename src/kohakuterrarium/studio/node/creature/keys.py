"""Which key of its provider the model of one creature uses first."""

import asyncio
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.terrarium.service.node.registry import node_op

_NONE = {"provider": "", "rotate": True, "keys": [], "wanted": "", "whose": "nobody"}


@node_op("keys.of_one")
async def of_one(service: Any, *, creature_id: str) -> dict[str, Any]:
    """The keys by id, name and state, never by their text."""
    agent = service.engine.get_creature(creature_id).agent
    if not hasattr(agent, "keys_now"):
        return _NONE
    return {**_NONE, **await asyncio.to_thread(agent.keys_now)}


@node_op("keys.choose_for_one")
async def choose_for_one(
    service: Any, *, creature_id: str, key_id: str
) -> dict[str, Any]:
    """Use ``key_id`` before the others, "" for the order of the settings; answers like
    ``of_one``."""
    agent = service.engine.get_creature(creature_id).agent
    if not hasattr(agent, "choose_key"):
        raise InvalidRequestError("This creature has no key to choose.")
    try:
        await asyncio.to_thread(agent.choose_key, key_id)
    except ValueError as exc:
        raise InvalidRequestError(str(exc)) from exc
    return await of_one(service, creature_id=creature_id)


__all__ = ["choose_for_one", "of_one"]
