"""Expose informational attachment-policy hints for live runtime targets.

Policies describe available inspection bindings but do not gate Chat or
Inspector access. Unknown or stopped targets return 404 so callers can omit the
hint without treating it as a runtime failure.
"""

from fastapi import Depends, HTTPException

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


@router.get("/policies/{creature_id}")
async def get_creature_policies(
    creature_id: str,
    service: TerrariumService = Depends(get_service),
) -> dict[str, list[str]]:
    """Return order-stable attachment policy codes for a creature or graph.

    The identifier is also tried as a session ID because the Inspector uses this
    route for graph hints.
    """
    try:
        return {"policies": await service.attach_policies(creature_id)}
    except KeyError:
        pass
    try:
        return {"policies": await service.session_attach_policies(creature_id)}
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found") from None


@router.get("/session_policies/{session_id}")
async def get_session_policies(
    session_id: str,
    service: TerrariumService = Depends(get_service),
) -> dict[str, list[str]]:
    """Return attachment policy codes for a local or worker-hosted graph."""
    try:
        return {"policies": await service.session_attach_policies(session_id)}
    except KeyError:
        raise HTTPException(404, f"session {session_id!r} not found") from None
