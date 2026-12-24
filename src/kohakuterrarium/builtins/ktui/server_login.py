"""Signing in to a KT server that asks who comes: its host token, an account, or both.

What is typed is kept for this run only (``servers.way_in``).
"""

import httpx
from kohakutui import App
from kohakutui.ui import Prompt

from kohakuterrarium.builtins.ktui.servers import client_of, refusal, let_in
from kohakuterrarium.builtins.ktui.words import say, tell

# the value of X-Auth-Required on a refusal
HOST, USER = "host", "user"
# how long it is shown why the last answer was not right
WHY_SECONDS = 15.0


async def _asks_for(url: str) -> str:
    """What the server at ``url`` wants to know first; "" when it lets this terminal in."""
    async with client_of(url) as http:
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
    started = None
    try:
        while wants := await _asks_for(url):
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
            if not await _ask(started, url, wants):
                return None
        return ""
    except httpx.HTTPError as exc:
        why = str(exc) or type(exc).__name__
        return f"{url}: {say('server not reachable: {why}', why=why)}"
    finally:
        if started is not None and app is None:
            started.stop()


async def _ask(app: App, url: str, wants: str) -> bool:
    """One round of questions; False when the user gave up."""
    if wants == HOST:
        token = await _typed(app, say("Host token of {url}", url=url), secret=True)
        if token is None:
            return False
        let_in(url, token=token)
        if await _asks_for(url) == HOST:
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
