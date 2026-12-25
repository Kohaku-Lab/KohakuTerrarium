"""``/api/app/at-login``: whether this server starts when its user logs in.

Everybody who gets in may read it, and whoever may change the settings of this KT
switches it, from any device. A server of the desktop app has no such start: the app
starts itself.
"""

import asyncio
import platform
from typing import Any

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.dependencies import (
    get_optional_user,
    require_operator,
    verify_admin_token,
)
from kohakuterrarium.api.auth.gates.caller import is_at_the_computer
from kohakuterrarium.api.routing import Router
from kohakuterrarium.hosting.running_server import RunningServer

router = Router()

NO_START = {"supported": False, "on": False, "gone": "", "to_outlive_logout": ""}


class AtLoginRequest(BaseModel):
    on: bool


def _runs_host(request: Request, user: User | None = Depends(get_optional_user)):
    """Dependency: whether the caller runs this KT, as the page decides it."""
    try:
        require_operator(request, user)
    except HTTPException:
        return False
    return True


def _server(request: Request) -> RunningServer | None:
    return getattr(request.app.state, "at_login", None)


def _seen(request: Request, now: dict[str, Any], runs_host: bool) -> dict[str, Any]:
    """The state as the caller may see it; ``computer`` is empty for a page that is on it."""
    if not runs_host:
        # The paths and names of this computer concern whoever runs it.
        now = {**now, "gone": "", "to_outlive_logout": ""}
    away = runs_host and now["supported"] and not is_at_the_computer(request)
    return {
        **now,
        "can_switch": runs_host and now["supported"],
        "computer": platform.node() if away else "",
    }


@router.get("/at-login")
async def get_at_login(
    request: Request,
    server: RunningServer | None = Depends(_server),
    runs_host: bool = Depends(_runs_host),
) -> dict[str, Any]:
    """Whether it can start at login, whether it does, and whether the caller may switch it."""
    now = NO_START if server is None else await asyncio.to_thread(server.state)
    return _seen(request, now, runs_host)


@router.put("/at-login", dependencies=[Depends(verify_admin_token)])
async def set_at_login(
    request: Request,
    body: AtLoginRequest,
    server: RunningServer | None = Depends(_server),
) -> dict[str, Any]:
    """Switch it; the server itself runs on."""
    if server is None:
        raise HTTPException(409, "this server does not start at login")
    try:
        now = await asyncio.to_thread(server.switch, body.on)
    except OSError as exc:
        raise HTTPException(409, str(exc)) from exc
    return _seen(request, now, runs_host=True)
