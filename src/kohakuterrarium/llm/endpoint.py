"""What the address of a model server says about it."""

import ipaddress
from urllib.parse import urlsplit

_NEAR_NAMES = (".local", ".lan", ".internal", ".home.arpa")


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
    )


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
