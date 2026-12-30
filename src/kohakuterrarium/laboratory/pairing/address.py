"""The address where paired machines come in, as a person types it and as KT uses it."""

import ipaddress
from urllib.parse import urlsplit

# What of an open address belongs to machines.
START = "/pair-machine/start"
WAIT = "/pair-machine/wait"
LINE = "/pair-machine/line"

# Before the address of a host that brings the line itself, over the SSH of its user. What
# follows is what the host calls this computer.
BROUGHT = "ssh://"

_SCHEMES = {"ws": "http", "wss": "https", "http": "http", "https": "https"}
_LINES = {"http": "ws", "https": "wss"}


def origin_of(typed: str) -> str:
    """``https://name.example`` for what was typed; raises ``ValueError`` for no address.

    Without a scheme an IP address and this computer mean ``http``, a name ``https``.
    """
    text = typed.strip().rstrip("/")
    given = "://" in text
    url = urlsplit(text if given else f"//{text}")
    host = url.hostname or ""
    if (
        not host
        or any(sign.isspace() for sign in text)
        or url.port == 0
        or url.username is not None
        or (given and url.scheme not in _SCHEMES)
    ):
        raise ValueError(f"not an address: {typed!r}")
    scheme = _SCHEMES[url.scheme] if given else _usual_scheme(host)
    shown = f"[{host}]" if ":" in host else host
    return f"{scheme}://{shown}" + (f":{url.port}" if url.port else "")


def _usual_scheme(host: str) -> str:
    if host == "localhost":
        return "http"
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return "https"
    return "http"


def is_brought(origin: str) -> bool:
    """Whether the host of this address comes to the machine, which waits for it."""
    return origin.startswith(BROUGHT)


def line_of(origin: str) -> str:
    """Where the WebSocket of a machine goes at ``origin``."""
    if is_brought(origin):
        return origin
    scheme, _, rest = origin.partition("://")
    return f"{_LINES[scheme]}://{rest}{LINE}"


def shown(origin: str) -> str:
    """``origin`` as short as it can be typed."""
    if is_brought(origin):
        return origin
    short = origin.partition("://")[2]
    return short if origin_of(short) == origin else origin


__all__ = [
    "BROUGHT",
    "LINE",
    "START",
    "WAIT",
    "is_brought",
    "line_of",
    "origin_of",
    "shown",
]
