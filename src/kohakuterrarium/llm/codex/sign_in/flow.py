"""Which way a Codex sign-in takes."""

import inspect
from collections.abc import Callable
from typing import Any

from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.codex.sign_in.browser import browser_login
from kohakuterrarium.llm.codex.sign_in.code import code_login
from kohakuterrarium.llm.sign_in.browser import has_browser, open_page
from kohakuterrarium.llm.sign_in.callback import NoCallbackPort
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

WAYS = ("", "browser", "code")


async def oauth_login(
    *,
    way: str = "",
    on_browser_url: Callable[[str], Any] | None = None,
    on_device_code: Callable[[str, str, int], Any] | None = None,
    open_browser: bool = True,
) -> CodexTokens:
    """Sign in with a ChatGPT account and save the login; cancelling ends it.

    ``way`` is ``browser`` or ``code``; empty means the browser where there is one.
    The code also takes over when no port is free for the browser to come back to.
    ``on_browser_url(url)`` or ``on_device_code(url, code, seconds)`` is told what
    the person needs, and may be a coroutine function; without it, the log is.
    """
    if way not in WAYS:
        raise ValueError(f"Unknown way to sign in: {way!r}")

    async def show_page(url: str) -> None:
        await _tell(on_browser_url, "Codex sign-in page", url=url)
        if open_browser:
            await open_page(url)

    async def show_code(url: str, code: str, seconds: int) -> None:
        await _tell(
            on_device_code, "Codex sign-in by code", url=url, code=code, seconds=seconds
        )

    if way == "browser" or (not way and has_browser()):
        try:
            return await browser_login(show_page)
        except NoCallbackPort as taken:
            logger.warning("Codex sign-in goes on with a code", error=str(taken))
    return await code_login(show_code)


async def _tell(callback: Callable[..., Any] | None, what: str, **values: Any) -> None:
    if callback is None:
        logger.warning(what, **values)
        return
    told = callback(*values.values())
    if inspect.isawaitable(told):
        await told


__all__ = ["WAYS", "oauth_login"]
