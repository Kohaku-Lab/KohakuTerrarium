"""Which picture model one creature uses, and how many of the last pictures go along."""

from typing import Any

import kohakuterrarium.builtins.tools.media.chosen as chosen
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.terrarium.service.node.registry import node_op


@node_op("pictures.of_one")
async def of_one(
    service: Any, *, creature_id: str, settings: dict[str, Any]
) -> dict[str, Any]:
    """What :func:`chosen.pictures_of` says; ``settings`` are those of the host."""
    agent = service.engine.get_creature(creature_id).agent
    return await chosen.pictures_of(agent, settings)


@node_op("pictures.choose_for_one")
async def choose_for_one(
    service: Any, *, creature_id: str, settings: dict[str, Any], **changes: Any
) -> dict[str, Any]:
    """Set ``model`` and ``last_pictures`` for one creature, None to follow what is
    said elsewhere; answers like ``of_one``."""
    agent = service.engine.get_creature(creature_id).agent
    try:
        await chosen.choose_pictures(agent, changes)
    except ValueError as exc:
        raise InvalidRequestError(str(exc)) from exc
    return await chosen.pictures_of(agent, settings)


__all__ = ["choose_for_one", "of_one"]
