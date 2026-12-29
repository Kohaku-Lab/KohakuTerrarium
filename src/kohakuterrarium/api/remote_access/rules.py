"""What the routes of ``/api/remote-access`` share."""

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel

from kohakuterrarium.api.auth.dependencies import (
    User,
    get_auth_config,
    get_optional_user,
    holds_admin_token,
)
from kohakuterrarium.api.auth.gates.caller import is_at_the_computer
from kohakuterrarium.api.auth.gates.entrance_mark import device_of
from kohakuterrarium.api.auth.gates.host_token import sends_host_token
from kohakuterrarium.api.auth.gates.page_mark import page_of
from kohakuterrarium.api.remote_access.manager import RemoteAccess
from kohakuterrarium.api.remote_access.ways.base import WayError


class CloseRequest(BaseModel):
    """The way to close; every one of that side without it."""

    way: str | None = None


def may_answer(
    request: Request, user: User | None = Depends(get_optional_user)
) -> bool:
    """Dependency: whether the caller is one KT knows, so that it may let others in.

    That is somebody at this computer, a device or page that was allowed here, whoever
    has the host token, or an administrator who signed in. Who may use the switch at all
    is asked besides. What an account may do for its own phones is in ``own_phones.py``.
    """
    host_token = get_auth_config(request).host_token
    return (
        is_at_the_computer(request)
        or (device_of(request.scope) or page_of(request.scope)) is not None
        or (user is not None and user.role == "admin")
        or holds_admin_token(request)
        or (bool(host_token) and sends_host_token(request.scope, host_token))
    )


def answers(may: bool = Depends(may_answer)) -> None:
    """Dependency: refuse everybody who may not let a new device or agent in."""
    if not may:
        message = (
            "a new device is allowed at the computer, on a paired device, "
            "with the host token, or by an administrator who signed in"
        )
        raise HTTPException(403, {"error": "not_known_here", "message": message})


def remote_access(request: Request) -> RemoteAccess:
    """Dependency: the switch of this server."""
    return request.app.state.remote_access


def refused(exc: WayError) -> HTTPException:
    return HTTPException(409, {"error": exc.reason, "message": str(exc)})


def no_longer_waits() -> HTTPException:
    message = "this device no longer waits"
    return HTTPException(409, {"error": "request_over", "message": message})


__all__ = [
    "CloseRequest",
    "answers",
    "may_answer",
    "no_longer_waits",
    "refused",
    "remote_access",
]
