"""What the address of a model server says about it."""

import asyncio
import ipaddress
import socket
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit

_NEAR_NAMES = (".local", ".lan", ".internal", ".home.arpa")
_KNOCK_SECONDS = 2.0
# Without a word from a server on this network, and to reach it.
_NEAR_SILENT_S, _NEAR_CONNECT_S = 3600.0, 30.0
# Addresses that a network among one's own computers, such as Tailscale, gives out.
_SHARED = ipaddress.ip_network("100.64.0.0/10")


def is_local_endpoint(base_url: str) -> bool:
    """Whether a base URL points at the operator's own machine.

    Local OpenAI-compatible servers (vLLM, Ollama, LM Studio) serve locally
    hosted weights whose limits models.dev knows nothing about.
    """
    try:
        url = urlsplit(base_url or "")
        host = url.hostname or ""
    except ValueError:
        return False
    if not host:
        return False
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return (
        address.is_loopback
        or address.is_private
        or address.is_link_local
        or address.is_unspecified
        or address in _SHARED
    )


def is_this_computer(base_url: str) -> bool:
    """Whether a base URL names the computer KT runs on."""
    try:
        host = urlsplit(base_url or "").hostname or ""
    except ValueError:
        return False
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or address.is_unspecified


def near_patience(timeout: Callable[..., Any], seconds: float) -> Any:
    """The ``timeout`` of an SDK, of ``seconds`` elsewhere, for a server on this network.

    A model of one's own may read a long prompt for many minutes before its first word.
    """
    return timeout(max(seconds, _NEAR_SILENT_S), connect=_NEAR_CONNECT_S)


async def listens(base_url: str) -> bool:
    """Whether something accepts connections at ``base_url``, known in two seconds."""
    url = urlsplit(base_url)
    port = url.port or (443 if url.scheme == "https" else 80)
    try:
        return await asyncio.wait_for(_answers(url.hostname, port), _KNOCK_SECONDS)
    except (OSError, asyncio.TimeoutError):
        return False


async def _answers(host: str | None, port: int) -> bool:
    """Whether one of the addresses of ``host`` does; all are tried at once."""
    loop = asyncio.get_running_loop()
    found = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    knocks = [
        asyncio.create_task(_knock(address, port))
        for address in dict.fromkeys(str(sockaddr[0]) for *_, sockaddr in found)
    ]
    try:
        for knock in asyncio.as_completed(knocks):
            if await knock:
                return True
        return False
    finally:
        for knock in knocks:
            knock.cancel()


async def _knock(address: str, port: int) -> bool:
    try:
        _, writer = await asyncio.open_connection(address, port)
    except OSError:
        return False
    writer.close()
    return True


def is_near(address: str) -> bool:
    """Whether ``address``, with or without a scheme, is on this computer or in its
    network."""
    text = address.strip()
    text = text if "://" in text else f"http://{text}"
    try:
        host = urlsplit(text).hostname or ""
    except ValueError:
        return False
    if not host:
        return False
    named = "." not in host or host.endswith(_NEAR_NAMES)
    return is_local_endpoint(text) or (":" not in host and named)
