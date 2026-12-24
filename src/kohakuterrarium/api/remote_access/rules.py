"""What the routes of ``/api/remote-access`` share."""

from fastapi import HTTPException, Request

from kohakuterrarium.api.auth.caller import is_at_the_computer
from kohakuterrarium.api.remote_access.manager import RemoteAccess
from kohakuterrarium.api.remote_access.ways.base import WayError


def at_the_computer(request: Request) -> None:
    """Dependency: refuse everybody who is not at this computer."""
    if not is_at_the_computer(request):
        message = "a new device can only be allowed at the computer"
        raise HTTPException(403, {"error": "only_at_computer", "message": message})


def remote_access(request: Request) -> RemoteAccess:
    """Dependency: the switch of this server."""
    return request.app.state.remote_access


def refused(exc: WayError) -> HTTPException:
    return HTTPException(409, {"error": exc.reason, "message": str(exc)})


def no_longer_waits() -> HTTPException:
    message = "this device no longer waits"
    return HTTPException(409, {"error": "request_over", "message": message})


__all__ = ["at_the_computer", "no_longer_waits", "refused", "remote_access"]
