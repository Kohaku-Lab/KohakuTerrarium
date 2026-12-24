"""Long work by its number: how far it is, what came out, and stopping it.

A job runs on its node and goes on when nobody asks for it. A finished one can be
read for some minutes.
"""

from typing import Any

from fastapi import Depends

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


def _shown(job: dict[str, Any]) -> dict[str, Any]:
    error = job["error"]
    return {**job, "error": error["message"] if error else None}


@router.get("/{job_id}")
async def get_job(
    job_id: str,
    seen: int = 0,
    wait: float = 0.0,
    service: TerrariumService = Depends(get_service),
) -> dict[str, Any]:
    """The state of a job: ``running``, ``done``, ``failed`` or ``cancelled``.

    With ``wait`` the answer comes when the job is newer than version ``seen``, or
    after so many seconds (20 at most).
    """
    return _shown(await service.read_job(job_id, seen=seen, wait=wait))


@router.delete("/{job_id}")
async def cancel_job(
    job_id: str, service: TerrariumService = Depends(get_service)
) -> dict[str, Any]:
    """Stop a running job and return its last state."""
    return _shown(await service.cancel_job(job_id))


__all__ = ["router"]
