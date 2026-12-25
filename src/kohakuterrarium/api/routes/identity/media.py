"""What opens sounds and videos: whether there is a converter, getting one, deleting it.

Everything takes ``node`` for a connected machine; without it this one is meant.
"""

from typing import Any

from fastapi import Depends, HTTPException

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import KTError
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router(dependencies=[Depends(verify_admin_token)])


async def _ask(service: TerrariumService, node: str, name: str) -> Any:
    try:
        return await service.node_call(
            f"media.{name}", {}, node=node or service.node_id
        )
    except KTError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/media")
async def get_media(
    node: str = "", service: TerrariumService = Depends(get_service)
) -> dict[str, Any]:
    """Which converter that machine uses, and what there is to download."""
    return await _ask(service, node, "settings")


@router.post("/media/set-up")
async def set_up_media(
    node: str = "", service: TerrariumService = Depends(get_service)
) -> dict[str, Any]:
    """Begin to download the converter; ``GET`` tells the stage and how it ended."""
    return await _ask(service, node, "set_up")


@router.delete("/media/converter")
async def remove_media(
    node: str = "", service: TerrariumService = Depends(get_service)
) -> dict[str, Any]:
    """Delete the converter that was downloaded; an installed one stays."""
    return await _ask(service, node, "remove")
