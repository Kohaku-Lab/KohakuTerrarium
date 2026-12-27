"""Somebody on the internet who knows the address of a KT and was never let in."""

import httpx

_SOCKET = {
    "Connection": "Upgrade",
    "Upgrade": "websocket",
    "Sec-WebSocket-Version": "13",
    "Sec-WebSocket-Key": "a3Qtb3V0c2lkZS1jaGVjaw==",
}
_CLAIMS = {
    "X-Forwarded-For": "127.0.0.1",
    "X-Real-IP": "127.0.0.1",
    "Forwarded": "for=127.0.0.1",
}
# A page, the API, a socket, each also with a claimed place, and what lies where a login
# in front of the address is off for agents.
_TRIES = (
    ("/", {"Accept": "text/html"}),
    ("/api/sessions/active", {}),
    ("/api/sessions/active", {"Host": "127.0.0.1:8001"}),
    ("/api/settings/keys", _CLAIMS),
    ("/ws/runtime/graph", _SOCKET),
    ("/ws/runtime/graph", {**_SOCKET, **_CLAIMS}),
    ("/agents/anything", {}),
    ("/agents/mcp", _CLAIMS),
    ("/agents/mcp/made-up", {}),
    ("/.well-known/anything", {}),
)


async def got_in(transport: httpx.AsyncBaseTransport, origin: str) -> list[tuple]:
    """Every try that was answered with anything but a refusal."""
    answered = []
    async with httpx.AsyncClient(transport=transport, timeout=20) as stranger:
        for path, headers in _TRIES:
            async with stranger.stream("GET", origin + path, headers=headers) as answer:
                if answer.status_code != 401:
                    answered.append((path, headers, answer.status_code))
    return answered
