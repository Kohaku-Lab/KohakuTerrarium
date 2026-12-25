"""One way to make an HTTP client, with the proxy and the certificates of the system.

The proxy is chosen for each request, so a client follows a proxy that the user switches
on or off. A connection that fails says what stood in the way, see ``launcher/outside``.
"""

import importlib
import socket
import sys
from types import ModuleType
from typing import TYPE_CHECKING, Any

from kohakuterrarium.utils.deferred import deferred

if TYPE_CHECKING:
    import httpx

transports_for = deferred("kohakuterrarium.utils.outside.transports:transports_for")

_FOR_THE_WAY = ("limits", "http1", "http2")


def async_client(**given: Any) -> "httpx.AsyncClient":
    """An ``httpx.AsyncClient`` for the outside; ``given`` is what it takes.

    One with a ``transport`` of its own keeps it.
    """
    httpx = importlib.import_module("httpx")
    return httpx.AsyncClient(**with_transport(httpx, given))


def client(**given: Any) -> "httpx.Client":
    """As :func:`async_client`, for code without an event loop."""
    httpx = importlib.import_module("httpx")
    return httpx.Client(**with_transport(httpx, given, blocking=True))


def sdk_client(name: str, **given: Any) -> Any:
    """The client for ``http_client`` of the SDK ``name``: ``openai`` or ``anthropic``."""
    sdk = importlib.import_module(name)
    kind = sdk.DefaultAsyncHttpxClient
    owners = (base.__module__.partition(".")[0] for base in kind.__mro__)
    library = next(name for name in owners if name.startswith("httpx"))
    limits = sdk.DEFAULT_CONNECTION_LIMITS
    ready = {"limits": limits, "socket_options": _kept_alive(), **given}
    return kind(**with_transport(sys.modules[library], ready))


def with_transport(
    library: ModuleType, given: dict[str, Any], blocking: bool = False
) -> dict[str, Any]:
    """What a client of ``library`` is ``given``, with the transport for the outside."""
    given = dict(given)
    options = {name: given[name] for name in _FOR_THE_WAY if name in given}
    if socket_options := given.pop("socket_options", None):
        options["socket_options"] = socket_options
    if given.get("transport") is None:
        given["transport"] = transports_for(library)[blocking](options)
    return given


def _kept_alive() -> list[tuple[int, int, int]]:
    """Signs of life after half a minute of silence.

    They hold a connection open through a network that drops silent ones, and end one
    whose other side is gone, as after a change of the address, within 90 seconds.
    """
    names = {"TCP_KEEPIDLE": 30, "TCP_KEEPINTVL": 10, "TCP_KEEPCNT": 6}
    known = [(getattr(socket, name, None), value) for name, value in names.items()]
    return [
        (socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1),
        *((socket.IPPROTO_TCP, name, value) for name, value in known if name),
    ]


__all__ = ["async_client", "client", "sdk_client", "with_transport"]
