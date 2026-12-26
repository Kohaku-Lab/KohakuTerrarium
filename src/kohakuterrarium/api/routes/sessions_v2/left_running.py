"""What commands of a session's creatures left running, such as a test server."""

from typing import Any

from fastapi import Depends, HTTPException

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.sessions.creature import left_running as programs
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


@router.get("/{session_id}/left-running")
async def list_left_running(
    session_id: str, service: TerrariumService = Depends(get_service)
) -> list[dict[str, Any]]:
    """What still runs after the command that started it has ended, the oldest first.

    ``here`` is false when its creature is gone, ``open`` when its session is closed:
    such a one is listed in every session. Nothing of it is ended by itself.
    """
    return await programs.left_running(service, session_id)


@router.post("/{session_id}/left-running/{left_id}/end")
async def end_left_running(
    session_id: str,
    left_id: str,
    node: str = "_host",
    service: TerrariumService = Depends(get_service),
) -> dict[str, str]:
    """End what a command left running on the machine ``node``."""
    ended = await programs.end_left_running(service, node, left_id)
    if ended is None:
        raise HTTPException(404, "It has ended already.")
    if not ended:
        raise HTTPException(409, "It does not end.")
    return {"status": "ended"}
