"""Signing in to a KT server that asks who comes: its host token, an account, or both.

What let this terminal in is kept on this computer (``servers.keep``), and forgotten once the
server does not take it any more.
"""

import asyncio
import sys
from urllib.parse import urlsplit

import httpx
from kohakutui import App
from kohakutui.ui import Prompt

from kohakuterrarium.terminal.ktui.remote.servers import (
    HOST,
    USER,
    client_of,
    keep,
    let_in,
    refusal,
    turned_away,
)
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.terminal.ktui.words_of_the_engine import tell
from kohakuterrarium.utils.network.host_api import is_loopback

# how long it is shown why the last answer was not right
WHY_SECONDS = 15.0
# servers that did not take what was known of them, until that is said
_changed: set[str] = set()
# servers whose sign-in was kept in this run, until ktui has said it, and whether a line in
# the terminal says it
_new: dict[str, bool] = {}


async def _asks_for(url: str) -> str:
    """What the server at ``url`` wants to know first; "" when it lets this terminal in."""
    async with client_of(url) as http:
        try:
            response = await http.get("/api/sessions/active")
        except httpx.ConnectTimeout:
            if not is_loopback(urlsplit(url).hostname or ""):
                raise
            # On a busy computer the first connection may come too late.
            response = await http.get("/api/sessions/active")
    if response.status_code != 401:
        return ""
    return response.headers.get("x-auth-required", "")


async def _log_in(url: str, name: str, password: str) -> str:
    """Why the account was not let in, or ""."""
    body = {"username": name, "password": password}
    async with client_of(url) as http:
        response = await http.post("/api/auth/login", json=body)
        if response.is_error:
            return refusal(response)
        let_in(url, cookies=dict(response.cookies))
    return ""


async def sign_in(url: str, app: App | None = None, ask: bool = True) -> str | None:
    """Asks for what the server at ``url`` wants to know until it lets this terminal in.

    Returns why it does not, None when the user gave up; "" once it does. Without ``ask``
    nothing is asked.
    """
    started, kept = None, False
    try:
        while wants := await _asks_for(url):
            if await asyncio.to_thread(turned_away, url, wants):
                _changed.add(url)
                continue
            if wants not in (HOST, USER) or not ask:
                return (
                    say("{url} asks for its host token: KT_HOST_TOKEN", url=url)
                    if wants == HOST
                    else say("{url} asks for an account", url=url)
                )
            if started is None:
                started = app or App(mode="inline", interrupt="event")
                started.start()
                tell(started)
            if url in _changed:
                _changed.discard(url)
                started.notify(_over(url, wants), "warning", ttl=WHY_SECONDS)
            if not await _ask(started, url, wants):
                return None
        if started is not None:
            kept = await asyncio.to_thread(keep, url)
        _changed.discard(url)
        if kept:
            _new[url] = app is None
        return ""
    except httpx.HTTPError as exc:
        why = str(exc) or type(exc).__name__
        return f"{url}: {say('server not reachable: {why}', why=why)}"
    finally:
        if started is not None and app is None:
            started.stop()
        if kept and app is None:
            print(kept_line(url), file=sys.stderr)


def newly_kept(url: str, above: bool) -> str:
    """Once after a sign-in was kept: that it is, and how to forget it; empty when a line in
    the terminal says so and that is seen ``above``."""
    printed = _new.pop(url, None)
    return "" if printed is None or (printed and above) else kept_line(url)


def kept_line(url: str) -> str:
    return say(
        "signed in to {url}, kept on this computer; to forget it: {command}",
        url=url,
        command=f"kt attach --forget --url {url}",
    )


def _over(url: str, wants: str) -> str:
    """That what was known of the server is not taken any more."""
    if wants == HOST:
        return say("{url} no longer accepts the earlier host token", url=url)
    return say("you are not signed in to {url} any more", url=url)


async def _ask(app: App, url: str, wants: str) -> bool:
    """One round of questions; False when the user gave up."""
    if wants == HOST:
        token = await _typed(app, say("Host token of {url}", url=url), secret=True)
        if token is None:
            return False
        let_in(url, token=token)
        if await _asks_for(url) == HOST:
            await asyncio.to_thread(turned_away, url, HOST)
            app.notify(say("this is not its host token"), "error", ttl=WHY_SECONDS)
        return True
    name = await _typed(app, say("Your account on {url}", url=url))
    if name is None:
        return False
    password = await _typed(app, say("Password of {name}", name=name), secret=True)
    if password is None:
        return False
    if why := await _log_in(url, name, password):
        app.notify(why, "error", ttl=WHY_SECONDS)
    return True


async def _typed(app: App, question: str, secret: bool = False) -> str | None:
    answer = await app.run_dialog_async(Prompt(question=question, secret=secret))
    return str(answer).strip() or None if answer else None
