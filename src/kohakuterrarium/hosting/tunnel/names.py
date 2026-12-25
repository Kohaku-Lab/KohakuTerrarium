"""Waiting for the name of a new public address to be known.

Whoever asks a name service too early makes it keep the answer "no such name", here for a
minute, elsewhere for longer. The servers of the name's own domain keep nothing, so
they are asked first, and nobody else before they know the name.
"""

import asyncio
import secrets
import socket
import struct
from contextlib import suppress
from typing import Any

from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.outside.clients import async_client

httpx = deferred_module("httpx")

DNS_PORT = 53
_NAME_SERVICE = "https://1.1.1.1/dns-query"
# Longer than the name service keeps "no such name" for a temporary address.
_NAME_SECONDS = 75
_OWN_PAUSE, _SERVICE_PAUSE = 1, 5
_ANSWER_SECONDS = 3
_AUTHORITATIVE, _ADDRESS, _INTERNET = 0x04, 1, 1


async def wait_for_name(name: str) -> None:
    """Return once ``name`` can be looked up, or after a while in any case."""
    clock = asyncio.get_running_loop().time
    until = clock() + _NAME_SECONDS
    async with async_client(timeout=5) as client:
        servers = await _own_servers(client, name)
        while clock() < until:
            known = await asyncio.to_thread(_own_servers_know, servers, name)
            if known is None:
                break
            if known:
                return
            await asyncio.sleep(_OWN_PAUSE)
        while clock() < until:
            if await _answers(client, name, "A"):
                return
            await asyncio.sleep(_SERVICE_PAUSE)


async def _own_servers(client: "httpx.AsyncClient", name: str) -> list[str]:
    """The name servers of the domain ``name`` lies in."""
    _, _, domain = name.partition(".")
    while "." in domain:
        if servers := await _answers(client, domain, "NS"):
            return [server.rstrip(".") for server in servers]
        _, _, domain = domain.partition(".")
    return []


async def _answers(client: "httpx.AsyncClient", name: str, kind: str) -> list[str]:
    """What the public name service says; nothing when it cannot be reached."""
    query = {"name": name, "type": kind}
    accept = {"Accept": "application/dns-json"}
    with suppress(httpx.HTTPError, ValueError, AttributeError, KeyError, TypeError):
        said: dict[str, Any] = (
            await client.get(_NAME_SERVICE, params=query, headers=accept)
        ).json()
        return [entry["data"] for entry in said.get("Answer") or []]
    return []


def _own_servers_know(servers: list[str], name: str) -> bool | None:
    """Whether all that answer know the name; None when none answers for itself."""
    known = [_ask(server, name) for server in servers]
    known = [answer for answer in known if answer is not None]
    return all(known) if known else None


def _ask(server: str, name: str) -> bool | None:
    """Ask one server for an address of ``name``, by UDP."""
    mark = secrets.token_bytes(2)
    labels = b"".join(bytes([len(part)]) + part for part in name.encode().split(b"."))
    question = struct.pack(">5H", 0, 1, 0, 0, 0) + labels
    question += struct.pack(">BHH", 0, _ADDRESS, _INTERNET)
    try:
        family, *_, place = socket.getaddrinfo(
            server, DNS_PORT, type=socket.SOCK_DGRAM
        )[0]
        with socket.socket(family, socket.SOCK_DGRAM) as sock:
            sock.settimeout(_ANSWER_SECONDS)
            sock.connect(place)
            sock.send(mark + question)
            answer = sock.recv(4096)
    except OSError:
        return None
    if len(answer) < 12 or answer[:2] != mark or not answer[2] & _AUTHORITATIVE:
        # Somebody else on the way answered, from what it remembers.
        return None
    return struct.unpack(">H", answer[6:8])[0] > 0


__all__ = ["wait_for_name"]
