"""What a WebSocket is opened with, so that it takes the way of the system."""

import asyncio
import importlib
from functools import lru_cache
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.launcher.outside.proxies import known_proxy, proxy_for
from kohakuterrarium.launcher.outside.trust import trusted


async def to_socket(url: str, connection: type | None = None) -> dict[str, Any]:
    """The options of ``websockets`` for a connection to ``url``, of the class
    ``connection`` when the caller has one of its own."""
    await asyncio.to_thread(proxy_for, url)
    return socket_way(url, connection)


def socket_way(url: str, connection: type | None = None) -> dict[str, Any]:
    """As :func:`to_socket`, at once: with what the system answered a moment ago."""
    way: dict[str, Any] = {"proxy": known_proxy(url) or None}
    way["create_connection"] = _connection(connection)
    if urlsplit(url).scheme in ("https", "wss"):
        way["ssl"] = trusted()
    return way


@lru_cache(maxsize=4)
def _connection(own: type | None) -> type:
    """The connection of ``websockets``, or ``own``, quiet about an end before its beginning.

    That is how one ends whose certificate is refused behind a proxy.
    """
    client = "websockets.asyncio.client"
    base = own or importlib.import_module(client).ClientConnection

    class Connection(base):
        begun = False

        def connection_made(self, transport: asyncio.BaseTransport) -> None:
            self.begun = True
            super().connection_made(transport)

        def connection_lost(self, exc: Exception | None) -> None:
            if self.begun:
                super().connection_lost(exc)

    return Connection


__all__ = ["socket_way", "to_socket"]
