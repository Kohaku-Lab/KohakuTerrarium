"""``/api/app/at-login``: whether this server starts when its user logs in.

Everybody who gets in may read it; it is switched at the computer, by whoever runs
this KT. A server of the desktop app has no such start: the app starts itself.
"""

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from kohakuterrarium.api.auth.caller import is_at_the_computer
from kohakuterrarium.api.auth.dependencies import get_optional_user, require_operator
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.serving.running_server import RunningServer

router = APIRouter()

NO_START = {"supported": False, "on": False, "gone": "", "to_outlive_logout": ""}


class AtLoginRequest(BaseModel):
    on: bool


def may_switch(
    request: Request, user: User | None = Depends(get_optional_user)
) -> bool:
    """Dependency: whether the caller runs this KT and sits at its computer."""
    try:
        require_operator(request, user)
    except HTTPException:
        return False
    return is_at_the_computer(request)


def _server(request: Request) -> RunningServer | None:
    return getattr(request.app.state, "at_login", None)


@router.get("/at-login")
async def get_at_login(
    server: RunningServer | None = Depends(_server), mine: bool = Depends(may_switch)
) -> dict[str, Any]:
    """Whether it can start at login, whether it does, and whether the caller may switch it."""
    now = NO_START if server is None else await asyncio.to_thread(server.state)
    if not mine:
        # The paths and names of this computer concern whoever runs it.
        now = {**now, "gone": "", "to_outlive_logout": ""}
    return {**now, "can_switch": mine and now["supported"]}


@router.put("/at-login", dependencies=[Depends(require_operator)])
async def set_at_login(
    body: AtLoginRequest,
    server: RunningServer | None = Depends(_server),
    mine: bool = Depends(may_switch),
) -> dict[str, Any]:
    """Switch it; the server itself runs on."""
    if not mine:
        message = "the start at login is switched at the computer that runs KT"
        raise HTTPException(403, {"error": "only_at_computer", "message": message})
    if server is None:
        raise HTTPException(409, "this server does not start at login")
    try:
        now = await asyncio.to_thread(server.switch, body.on)
    except OSError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {**now, "can_switch": now["supported"]}
