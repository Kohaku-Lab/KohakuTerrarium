"""How the server runs, for routes that act on its machine."""

from starlette.requests import HTTPConnection


def is_source_development(connection: HTTPConnection) -> bool:
    """Whether this HTTP or WebSocket connection belongs to source desktop mode."""
    return getattr(connection.app.state, "desktop_source", False)
