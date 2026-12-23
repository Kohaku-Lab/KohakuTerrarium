"""Signing in with a code that the person enters on any device."""

import asyncio
import time
from collections.abc import Awaitable, Callable

from kohakuterrarium.llm.codex import auth
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.codex.sign_in.exchange import (
    SERVICE,
    exchange_code,
    post,
    refused,
)
from kohakuterrarium.llm.sign_in.failure import SignInFailed
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.logging import get_logger

httpx = deferred_module("httpx")

logger = get_logger(__name__)

SECONDS = 900
SLOWEST_POLL = 30

Show = Callable[[str, str, int], Awaitable[None]]


async def code_login(show: Show) -> CodexTokens:
    """Sign in by the code that ``show(url, code, seconds)`` presents; saves the login.

    Raises ``TimeoutError`` when the code was not confirmed in time.
    """
    answer = await post(
        "/api/accounts/deviceauth/usercode", json={"client_id": auth.CLIENT_ID}
    )
    if answer.status_code == 404:
        raise SignInFailed("code_off", service=SERVICE)
    if not answer.is_success:
        raise refused(answer)
    device, code = _fields(answer, "device_auth_id", "user_code")
    await show(f"{auth.ISSUER}/codex/device", code, SECONDS)
    pause = max(1, int(answer.json().get("interval") or 5))
    grant, verifier = await _confirmed(device, code, pause)
    back = f"{auth.ISSUER}/deviceauth/callback"
    return await exchange_code(grant, verifier, back)


def _fields(answer: "httpx.Response", *names: str) -> list[str]:
    try:
        return [answer.json()[name] for name in names]
    except (ValueError, KeyError, TypeError) as error:
        raise SignInFailed("no_code", service=SERVICE) from error


async def _confirmed(device: str, code: str, pause: int) -> list[str]:
    """The authorization code and its verifier, once the person confirmed ``code``."""
    deadline = time.monotonic() + SECONDS
    while time.monotonic() < deadline:
        status = 0
        try:
            answer = await post(
                "/api/accounts/deviceauth/token",
                json={"device_auth_id": device, "user_code": code},
            )
            status = answer.status_code
        except SignInFailed as away:
            # The network may come back before the code runs out.
            logger.debug("Codex sign-in: no answer while waiting", error=str(away))
        if status == 200:
            return _fields(answer, "authorization_code", "code_verifier")
        if status == 429:
            pause = min(pause + 5, SLOWEST_POLL)
        elif status not in (0, 403, 404):
            raise refused(answer)
        await asyncio.sleep(pause)
    raise TimeoutError(f"The code was not confirmed within {SECONDS // 60} minutes")


__all__ = ["SECONDS", "Show", "code_login"]
