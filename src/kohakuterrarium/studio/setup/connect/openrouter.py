"""Sign-in with OpenRouter, which hands KT a key of its own (OAuth with PKCE)."""

import asyncio
import base64
import hashlib
import secrets
from collections.abc import Awaitable, Callable
from urllib.parse import parse_qs, urlencode, urlsplit


from kohakuterrarium.studio.setup.problems import problem
from kohakuterrarium.utils.deferred import deferred_module

httpx = deferred_module("httpx")

AUTH_URL = "https://openrouter.ai/auth"
EXCHANGE_URL = "https://openrouter.ai/api/v1/auth/keys"
LIFETIME = 600

_PAGE = (
    b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\n"
    b"Connection: close\r\n\r\n<!doctype html><title>KohakuTerrarium</title>"
    b"<p>Done. You can close this page and return to KohakuTerrarium.</p>"
)


async def sign_in(
    show: Callable[[str, bool], Awaitable[None]],
    pasted: Awaitable[str],
    *,
    same_computer: bool,
) -> str:
    """Run the sign-in and return the new key.

    ``show(url, paste)`` presents the page. On the same computer the browser
    comes back to a local port; elsewhere the page shows a code, and ``pasted``
    resolves to what the user pasted.
    """
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode()).digest()
    query = {
        "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
        "code_challenge_method": "S256",
        "key_label": "KohakuTerrarium",
    }
    try:
        if same_computer:
            code = await _code_from_browser(show, query)
        else:
            await show(f"{AUTH_URL}?{urlencode(query)}", True)
            code = await asyncio.wait_for(pasted, LIFETIME)
    except asyncio.TimeoutError:
        raise problem("code_expired", "new_code", "other_way") from None
    return await _exchange(code.strip(), verifier)


async def _code_from_browser(
    show: Callable[[str, bool], Awaitable[None]], query: dict[str, str]
) -> str:
    state = secrets.token_urlsafe(24)
    received: asyncio.Future[str] = asyncio.get_running_loop().create_future()

    async def answer(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        try:
            line = (await asyncio.wait_for(reader.readline(), 10)).decode("latin-1")
            values = parse_qs(urlsplit(line.split(" ")[1]).query)
            writer.write(_PAGE)
            await writer.drain()
            code = values.get("code", [""])[0]
            if code and values.get("state") == [state] and not received.done():
                received.set_result(code)
        except (OSError, IndexError, asyncio.TimeoutError):
            return
        finally:
            writer.close()

    server = await asyncio.start_server(answer, "127.0.0.1", 0)
    async with server:
        port = server.sockets[0].getsockname()[1]
        back = f"http://localhost:{port}/callback"
        await show(
            f"{AUTH_URL}?{urlencode({'callback_url': back, 'state': state, **query})}",
            False,
        )
        return await asyncio.wait_for(received, LIFETIME)


async def _exchange(code: str, verifier: str) -> str:
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            EXCHANGE_URL,
            json={
                "code": code,
                "code_verifier": verifier,
                "code_challenge_method": "S256",
            },
        )
    if response.status_code in (400, 403):
        raise problem("code_expired", "new_code", "other_way")
    response.raise_for_status()
    return str(response.json()["key"])


__all__ = ["AUTH_URL", "EXCHANGE_URL", "LIFETIME", "sign_in"]
