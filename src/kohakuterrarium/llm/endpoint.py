"""What the address of a model server says about it."""

import asyncio
import ipaddress
from urllib.parse import urlsplit

_NEAR_NAMES = (".local", ".lan", ".internal", ".home.arpa")
_KNOCK_SECONDS = 2.0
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


async def listens(base_url: str) -> bool:
    """Whether something accepts connections at ``base_url``, known in two seconds."""
    url = urlsplit(base_url)
    port = url.port or (443 if url.scheme == "https" else 80)
    # a name with several addresses is tried at all of them, not one after the other
    opening = asyncio.open_connection(url.hostname, port, happy_eyeballs_delay=0.1)
    try:
        _, writer = await asyncio.wait_for(opening, _KNOCK_SECONDS)
    except (OSError, asyncio.TimeoutError):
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
