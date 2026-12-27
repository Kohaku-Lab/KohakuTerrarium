"""Whether a public address leads to the entrance of this KT.

The gate signs its refusal of a stranger, which nobody else can do. The login of Cloudflare
Access, which a user can put in front of their own domain, stands for the gate behind it.
"""

import re
import secrets
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from kohakuterrarium.api.remote_access.entrance.gate import CHECK_HEADER, PROOF_HEADER
from kohakuterrarium.utils.deferred import deferred_module

httpx = deferred_module("httpx")

LeadsHere = Callable[[str, Callable[[str], str]], Awaitable[bool]]

_TIMEOUT_SECONDS = 10
# Lies where a login in front of the address may be off, because agents cannot pass it.
_PATH = "/agents/reached"
# Where Access says how to log in, on the host it protects.
_ACCESS_FACTS = "/.well-known/cloudflare-access-protected-resource/"


async def leads_here(
    origin: str,
    proof: Callable[[str], str],
    transport: "httpx.AsyncBaseTransport | None" = None,
) -> bool:
    """Ask the address once; ``proof`` is what the gate answers to a random value."""
    check, url = secrets.token_urlsafe(16), origin + _PATH
    headers = {
        "Accept": "application/json",
        "User-Agent": "kohakuterrarium",
        # ngrok puts a notice in front of the first visit; this asks for the page itself.
        "ngrok-skip-browser-warning": "1",
        CHECK_HEADER: check,
    }
    try:
        async with (
            httpx.AsyncClient(
                timeout=_TIMEOUT_SECONDS,
                follow_redirects=False,
                trust_env=False,
                transport=transport,
            ) as client,
            client.stream("GET", url, headers=headers) as answer,
        ):
            status, said = answer.status_code, answer.headers
    except (httpx.HTTPError, httpx.InvalidURL):
        return False
    if status in (302, 303, 307):
        return _is_access_login(said.get("location", ""))
    signed = said.get(PROOF_HEADER, "").encode()
    return status == 401 and (
        secrets.compare_digest(signed, proof(check).encode())
        or _is_access_refusal(said.get("www-authenticate", ""), url)
    )


def _is_access_login(location: str) -> bool:
    """Whether a redirect leads to the login page of Cloudflare Access."""
    try:
        to = urlsplit(location)
        host = to.hostname or ""
    except ValueError:
        return False
    return (
        to.scheme == "https"
        and host.endswith(".cloudflareaccess.com")
        and to.path.startswith("/cdn-cgi/access/login")
    )


def _is_access_refusal(challenge: str, url: str) -> bool:
    """Whether a 401 is the one of Access with "Managed OAuth", for this very address."""
    here = urlsplit(url)
    named = f"{here.scheme}://{here.netloc}{_ACCESS_FACTS}"
    found = re.search(r'\bresource_metadata="([^"]*)"', challenge)
    return found is not None and found.group(1).startswith(named)


__all__ = ["LeadsHere", "leads_here"]
