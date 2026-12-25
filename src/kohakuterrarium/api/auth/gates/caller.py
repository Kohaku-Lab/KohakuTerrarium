"""Who asks: somebody at this computer, or anybody else."""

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


def is_at_the_computer(conn: HTTPConnection) -> bool:
    """Whether the person asking sits at this computer, on one of its own pages.

    A page of any other site can also send requests to this computer from its browser,
    so the page's address counts as much as the caller's.
    """
    names = [conn.headers.get("host", "")]
    names += [urlsplit(origin).netloc for origin in conn.headers.getlist("origin")]
    return (
        (conn.client.host if conn.client else "") in _LOOPBACK
        and device_of(conn.scope) is None
        and not came_from_public(conn.scope)
        and all(host_name(name) in _LOOPBACK for name in names)
        and not any(name in conn.headers for name in _PROXY_HEADERS)
        # Browsers speak 1.1; a proxy that adds no header often speaks 1.0.
        and conn.scope.get("http_version") != "1.0"
    )


__all__ = ["is_at_the_computer"]
