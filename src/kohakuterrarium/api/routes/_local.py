"""How the server runs, for routes that act on its machine."""

from starlette.requests import HTTPConnection, Request

LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})


def is_local(request: Request) -> bool:
    """Whether the request comes from this machine."""
    return (request.client.host if request.client else "") in LOOPBACK


def is_source_development(connection: HTTPConnection) -> bool:
    """Whether this HTTP or WebSocket connection belongs to source desktop mode."""
    return getattr(connection.app.state, "desktop_source", False)
