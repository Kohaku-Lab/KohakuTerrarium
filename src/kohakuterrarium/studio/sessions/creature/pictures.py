"""The picture model of a creature, wherever it runs."""

import asyncio
from typing import Any

from kohakuterrarium.llm.pictures.choice import get_last_pictures, get_picture_model
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.studio.node import operations
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.service.service import TerrariumService

operations.load()


def _settings() -> dict[str, Any]:
    return {"model": get_picture_model(), "last_pictures": get_last_pictures()}


async def pictures_of(service: TerrariumService, creature_id: str) -> dict[str, Any]:
    """``has`` (whether it can make pictures), ``model``, ``name``, ``whose`` choice that
    is (``here``, ``creature``, ``settings`` or ``nobody``), ``last_pictures`` and
    ``last_whose``."""
    settings = await asyncio.to_thread(_settings)
    args = {"creature_id": creature_id, "settings": settings}
    try:
        return await service.node_call("pictures.of_one", args, creature=creature_id)
    except NodeOperationError:
        # an older KT on its machine
        return {"has": False}


async def choose_pictures(
    service: TerrariumService, creature_id: str, changes: dict[str, Any]
) -> dict[str, Any]:
    """Set ``model`` or ``last_pictures`` for this creature; None follows the settings."""
    settings = await asyncio.to_thread(_settings)
    if model := changes.get("model"):
        # Choosing a model of a sign-in that another program made is the yes to it.
        await asyncio.to_thread(login_consent.choose, str(model).partition("/")[0])
    args = {"creature_id": creature_id, "settings": settings, **changes}
    return await service.node_call(
        "pictures.choose_for_one", args, creature=creature_id
    )


__all__ = ["choose_pictures", "pictures_of"]
