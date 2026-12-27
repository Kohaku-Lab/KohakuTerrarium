"""Which way a Codex sign-in takes."""

import asyncio
import inspect
from collections.abc import Awaitable, Callable
from typing import Any

from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.codex.sign_in.browser import browser_login
from kohakuterrarium.llm.codex.sign_in.code import code_login
from kohakuterrarium.llm.codex.sign_in.exchange import SERVICE
from kohakuterrarium.llm.sign_in.browser import has_browser, open_page
from kohakuterrarium.llm.sign_in.failure import NoCallbackPort, SignInFailed
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

WAYS = ("", "browser", "code", "paste")

# The sign-in of this process: there is one login file, and one port to come back to.
_running: asyncio.Task[CodexTokens] | None = None


async def oauth_login(
    *,
    way: str = "",
    on_browser_url: Callable[[str], Any] | None = None,
    on_device_code: Callable[[str, str, int], Any] | None = None,
    open_browser: bool = True,
    pasted: Awaitable[str] | None = None,
) -> CodexTokens:
    """Sign in with a ChatGPT account and save the login; cancelling ends it.

    A new sign-in ends the one that runs, which fails with ``replaced``.

    ``way`` is ``browser``, ``code``, or ``paste`` for a browser that cannot come back
    here, so that ``pasted`` brings its code; empty means the browser where there is
    one. The code also takes over when no port is free for the browser to come back to.
    ``on_browser_url(url)`` or ``on_device_code(url, code, seconds)`` is told what
    the person needs, and may be a coroutine function; without it, the log is.
    """
    if way not in WAYS:
        raise ValueError(f"Unknown way to sign in: {way!r}")
    if way == "paste" and pasted is None:
        raise ValueError("Somebody has to bring the code back")
    global _running
    earlier = _running
    if earlier is not None:
        earlier.cancel()

    async def show_page(url: str) -> None:
        await _tell(on_browser_url, "Codex sign-in page", url=url)
        if open_browser and way != "paste":
            await open_page(url)

    async def show_code(url: str, code: str, seconds: int) -> None:
        await _tell(
            on_device_code, "Codex sign-in by code", url=url, code=code, seconds=seconds
        )

    async def sign_in() -> CodexTokens:
        if earlier is not None:
            await asyncio.wait({earlier})
        if way == "paste":
            return await browser_login(show_page, pasted, comes_back=False)
        if way == "browser" or (not way and has_browser()):
            try:
                return await browser_login(show_page, pasted)
            except NoCallbackPort as taken:
                logger.warning("Codex sign-in goes on with a code", error=str(taken))
        return await code_login(show_code)

    login = _running = asyncio.create_task(sign_in())
    try:
        await asyncio.wait({login})
    finally:
        login.cancel()
        await asyncio.gather(login, return_exceptions=True)
        if _running is login:
            _running = None
    if login.cancelled():
        raise SignInFailed("replaced", service=SERVICE)
    return login.result()


async def _tell(callback: Callable[..., Any] | None, what: str, **values: Any) -> None:
    if callback is None:
        logger.warning(what, **values)
        return
    told = callback(*values.values())
    if inspect.isawaitable(told):
        await told


__all__ = ["WAYS", "oauth_login"]
