"""Requests to addresses on the internet that others chose, never to this computer or its network."""

import asyncio
import ipaddress
import socket
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from kohakuterrarium.utils.deferred import deferred

proxy_for = deferred("kohakuterrarium.launcher.outside.proxies:proxy_for")


class NotOnInternetError(Exception):
    """An address leads to this computer, its network or nowhere."""


async def _public_address(host: str) -> str:
    """An address of ``host`` on the internet; one inside a network is refused."""
    found = await asyncio.get_running_loop().getaddrinfo(
        host, 443, type=socket.SOCK_STREAM
    )
    addresses = [ipaddress.ip_address(row[4][0].partition("%")[0]) for row in found]
    if not addresses or not all(one.is_global for one in addresses):
        raise NotOnInternetError("it is not on the internet")
    return str(addresses[0])


async def pinned(url: str) -> dict[str, Any]:
    """``url``, ``headers`` and ``extensions`` of an httpx request to an https address.

    The address that was looked at is the one that is asked. A proxy looks names up
    itself, so with one the request goes out as it is.
    """
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise NotOnInternetError("not an https address")
    if await asyncio.to_thread(proxy_for, url):
        return {"url": url, "headers": {}, "extensions": {}}
    address = await _public_address(parts.hostname)
    netloc = f"[{address}]" if ":" in address else address
    if parts.port is not None:
        netloc += f":{parts.port}"
    host = parts.netloc.rpartition("@")[2]
    return {
        "url": urlunsplit(parts._replace(netloc=netloc)),
        "headers": {"Host": host},
        "extensions": {"sni_hostname": parts.hostname},
    }


__all__ = ["NotOnInternetError", "pinned"]
