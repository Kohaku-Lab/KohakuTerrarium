"""Guard for routes that act on the machine running the server."""

from fastapi import HTTPException, Request
from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.entrance_mark import device_of
from kohakuterrarium.api.auth.public_requests import came_from_public

LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})


def is_local(request: HTTPConnection) -> bool:
    """Whether the request comes from this machine, and not through a tunnel on it."""
    return (
        (request.client.host if request.client else "") in LOOPBACK
        and device_of(request.scope) is None
        and not came_from_public(request.scope)
    )


def local_only(request: Request, message: str) -> None:
    """Refuse requests from other machines with ``message``."""
    if not is_local(request):
        raise HTTPException(403, message)


def is_source_development(connection: HTTPConnection) -> bool:
    """Whether this HTTP or WebSocket connection belongs to source desktop mode."""
    return getattr(connection.app.state, "desktop_source", False)
