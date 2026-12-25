"""What a WebSocket is opened with, so that it takes the way of the system."""

import asyncio
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.launcher.outside.proxies import known_proxy, proxy_for
from kohakuterrarium.launcher.outside.trust import trusted


async def to_socket(url: str) -> dict[str, Any]:
    """The options of ``websockets`` for a connection to ``url``."""
    await asyncio.to_thread(proxy_for, url)
    return socket_way(url)


def socket_way(url: str) -> dict[str, Any]:
    """As :func:`to_socket`, at once: with what the system answered a moment ago."""
    way: dict[str, Any] = {"proxy": known_proxy(url) or None}
    if urlsplit(url).scheme in ("https", "wss"):
        way["ssl"] = trusted()
    return way


__all__ = ["socket_way", "to_socket"]
