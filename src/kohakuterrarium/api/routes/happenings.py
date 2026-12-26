"""What happens on the devices of an account: told by them, and the last ones to look at."""

import asyncio
import time
from pathlib import Path
from typing import Any

from fastapi import Depends, Request
from pydantic import BaseModel, Field

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.managers.keeper import AccountManagers
from kohakuterrarium.api.routes.gems.gems import get_gems
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.happenings import Happenings
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.timing.happenings import MOST_CHARS, Happening

router = Router()


class HappeningBody(BaseModel):
    """``source`` names the device; ``at`` is in seconds since 1970, now when left out."""

    source: str = Field(min_length=1, max_length=MOST_CHARS)
    what: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,39}$")
    which: str = Field(default="", max_length=MOST_CHARS)
    at: float | None = Field(default=None, gt=0)


def _of_account(
    request: Request, gems: AccountManagers = Depends(get_gems)
) -> Happenings:
    """Dependency: those of the caller's account."""
    folder: Path = gems.session_dirs()[0]
    known: dict[Path, Happenings] = request.app.state.happenings
    return known.setdefault(folder, Happenings(folder))


@router.get("")
async def last_happenings(
    happenings: Happenings = Depends(_of_account),
) -> dict[str, Any]:
    return {"happenings": await asyncio.to_thread(happenings.recent)}


@router.post("")
async def happened(
    body: HappeningBody,
    happenings: Happenings = Depends(_of_account),
    gems: AccountManagers = Depends(get_gems),
    service: TerrariumService = Depends(get_service),
) -> dict[str, Any]:
    """Wake who waits for it. The same one sent again wakes nobody twice."""
    now = time.time()
    # The clock of a device may be ahead.
    at = now if body.at is None else min(body.at, now)
    told = Happening(body.source, body.what, at, " ".join(body.which.split()))
    return await happenings.take(service, gems.ask, told)


__all__ = ["router"]
