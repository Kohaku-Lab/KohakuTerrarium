"""Signing in with the browser of this computer, which comes back by itself."""

import base64
import hashlib
import secrets
from collections.abc import Awaitable, Callable
from urllib.parse import urlencode

from kohakuterrarium.llm.codex import auth
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.codex.sign_in.exchange import SERVICE, exchange_code
from kohakuterrarium.utils.deferred import deferred

Callback = deferred("kohakuterrarium.llm.sign_in.callback:Callback")
in_time = deferred("kohakuterrarium.llm.sign_in.callback:in_time")

# The two ports that the login server accepts for this client.
PORTS = (1455, 1457)
HOST = "127.0.0.1"
PATH = "/auth/callback"
SECONDS = 600
SCOPE = "openid profile email offline_access"
# KT signs in under its own name with the client id of the Codex CLI.
ORIGINATOR = "kohakuterrarium"


async def browser_login(
    show: Callable[[str], Awaitable[None]],
    pasted: Awaitable[str] | None = None,
    *,
    comes_back: bool = True,
) -> CodexTokens:
    """Sign in on the page that ``show(url)`` presents, and save the login.

    ``pasted`` is the code from the address at which the browser ended, for a browser
    that does not reach this computer; without ``comes_back`` it is the only way.

    Raises ``NoCallbackPort`` when neither port is free, and ``TimeoutError``
    when nobody finished in time.
    """
    verifier, challenge = pkce()
    state = secrets.token_urlsafe(32)

    async def present(redirect_uri: str) -> None:
        await show(authorize_url(redirect_uri, challenge, state))

    async def exchange(code: str, redirect_uri: str) -> CodexTokens:
        return await exchange_code(code, verifier, redirect_uri)

    if not comes_back:
        redirect_uri = f"http://{HOST}:{PORTS[0]}{PATH}"
        await present(redirect_uri)
        return await exchange(await in_time(pasted, SECONDS), redirect_uri)
    callback = Callback(SERVICE, state, path=PATH, host=HOST, ports=PORTS)
    return await callback.complete(present, exchange, SECONDS, pasted)


def pkce() -> tuple[str, str]:
    """A PKCE verifier and its S256 challenge."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode()).digest()
    return verifier, base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def authorize_url(redirect_uri: str, challenge: str, state: str) -> str:
    """The page on which the person signs in."""
    query = {
        "response_type": "code",
        "client_id": auth.CLIENT_ID,
        "redirect_uri": redirect_uri,
        "scope": SCOPE,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": state,
        "id_token_add_organizations": "true",
        "codex_cli_simplified_flow": "true",
        "originator": ORIGINATOR,
    }
    return f"{auth.ISSUER}/oauth/authorize?{urlencode(query)}"


__all__ = ["PORTS", "SECONDS", "authorize_url", "browser_login", "pkce"]
