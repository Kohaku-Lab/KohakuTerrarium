"""KT tries to get in at its own public address without being paired.

The gate signs its refusal. An answer that lets the caller in, or that somebody else
gave, means the address does not lead to a guarded entrance.
"""

import secrets
from collections.abc import Callable
from typing import Literal

from kohakuterrarium.api.remote_access.entrance.gate import CHECK_HEADER, PROOF_HEADER
from kohakuterrarium.utils.deferred import deferred_module

httpx = deferred_module("httpx")

Outcome = Literal["blocked", "open", "unreachable"]

_TIMEOUT_SECONDS = 10
_HANDSHAKE = {
    "Connection": "Upgrade",
    "Upgrade": "websocket",
    "Sec-WebSocket-Version": "13",
}
# One page, two API calls and one socket; what a visitor would claim about itself
# must not help either.
_ATTEMPTS: tuple[tuple[str, dict[str, str]], ...] = (
    ("/", {"Accept": "text/html"}),
    ("/api/sessions/active", {"Accept": "application/json"}),
    ("/api/settings/keys", {"X-Forwarded-For": "127.0.0.1"}),
    ("/ws/runtime/graph", _HANDSHAKE),
)
_VISITOR = {
    "User-Agent": "kt-entrance-check",
    # ngrok puts a notice in front of the first visit; this asks for the page itself.
    "ngrok-skip-browser-warning": "1",
}


async def try_to_get_in(
    origin: str,
    proof: Callable[[str], str],
    transport: "httpx.AsyncBaseTransport | None" = None,
) -> Outcome:
    """How the address answers somebody who is not paired."""
    outcomes = []
    async with httpx.AsyncClient(
        timeout=_TIMEOUT_SECONDS,
        follow_redirects=False,
        trust_env=False,
        transport=transport,
    ) as client:
        for path, headers in _ATTEMPTS:
            outcomes.append(await _attempt(client, origin + path, headers, proof))
            if outcomes[-1] == "open":
                return "open"
    return "blocked" if set(outcomes) == {"blocked"} else "unreachable"


async def _attempt(
    client: "httpx.AsyncClient",
    url: str,
    headers: dict[str, str],
    proof: Callable[[str], str],
) -> Outcome:
    check = secrets.token_urlsafe(16)
    sent = {**_VISITOR, **headers, CHECK_HEADER: check}
    if "Upgrade" in headers:
        sent["Sec-WebSocket-Key"] = "a3Qtb3V0c2lkZS1jaGVjaw=="
    try:
        async with client.stream("GET", url, headers=sent) as answer:
            status, signed = answer.status_code, answer.headers.get(PROOF_HEADER, "")
    except (httpx.HTTPError, httpx.InvalidURL):
        return "unreachable"
    if status == 401 and secrets.compare_digest(signed.encode(), proof(check).encode()):
        return "blocked"
    # An error page of the tunnel company lets nobody in and proves nothing.
    return "open" if status < 400 else "unreachable"


__all__ = ["Outcome", "try_to_get_in"]
