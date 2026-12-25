"""Sign-in with OpenRouter, which hands KT a key of its own (OAuth with PKCE)."""

import asyncio
import base64
import hashlib
import secrets
from collections.abc import Awaitable, Callable
from urllib.parse import urlencode

from kohakuterrarium.llm.sign_in.failure import SignInFailed
from kohakuterrarium.studio.setup.problems import problem
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.outside.clients import async_client

httpx = deferred_module("httpx")
Callback = deferred("kohakuterrarium.llm.sign_in.callback:Callback")

AUTH_URL = "https://openrouter.ai/auth"
EXCHANGE_URL = "https://openrouter.ai/api/v1/auth/keys"
LIFETIME = 600
SERVICE = "OpenRouter"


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
            return await _with_browser(show, query, verifier)
        await show(f"{AUTH_URL}?{urlencode(query)}", True)
        code = await asyncio.wait_for(pasted, LIFETIME)
        return await _exchange(code.strip(), verifier)
    except (TimeoutError, asyncio.TimeoutError):
        raise problem("code_expired", "new_code", "other_way") from None
    except SignInFailed as failed:
        raise problem(
            "sign_in_failed", "retry", "other_way", detail=str(failed)
        ) from failed


async def _with_browser(
    show: Callable[[str, bool], Awaitable[None]], query: dict[str, str], verifier: str
) -> str:
    state = secrets.token_urlsafe(24)

    async def present(back: str) -> None:
        address = urlencode({"callback_url": back, "state": state, **query})
        await show(f"{AUTH_URL}?{address}", False)

    async def exchange(code: str, _: str) -> str:
        return await _exchange(code, verifier)

    callback = Callback(SERVICE, state, host="localhost")
    return await callback.complete(present, exchange, LIFETIME)


async def _exchange(code: str, verifier: str) -> str:
    async with async_client(timeout=30) as client:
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
