"""Who asks: somebody at this computer, or anybody else, and by which way."""

from urllib.parse import urlsplit

from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.gates.entrance_mark import device_of
from kohakuterrarium.api.auth.gates.public_requests import came_from_public, host_name

_LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})
_PROXY_HEADERS = (
    "forwarded",
    "x-forwarded-for",
    "x-forwarded-host",
    "x-real-ip",
    "via",
)


def came_another_way(conn: HTTPConnection) -> bool:
    """Whether a request came from elsewhere, under another name or through a proxy, and not
    straight from a program or browser of this computer."""
    return (
        (conn.client.host if conn.client else "") not in _LOOPBACK
        or host_name(conn.headers.get("host", "")) not in _LOOPBACK
        or came_from_public(conn.scope)
        or any(name in conn.headers for name in _PROXY_HEADERS)
        # Browsers speak 1.1; a proxy that adds no header often speaks 1.0.
        or conn.scope.get("http_version") == "1.0"
    )


def is_at_the_computer(conn: HTTPConnection) -> bool:
    """Whether the person asking sits at this computer, on one of its own pages.

    A page of any other site can also send requests to this computer from its browser,
    so the page's address counts as much as the caller's.
    """
    pages = [urlsplit(origin).netloc for origin in conn.headers.getlist("origin")]
    return (
        device_of(conn.scope) is None
        and not came_another_way(conn)
        and all(host_name(page) in _LOOPBACK for page in pages)
    )


__all__ = ["came_another_way", "is_at_the_computer"]
