"""The last step of both ways: an authorization code becomes the saved login."""

import time

from kohakuterrarium.launcher.outside.told import way_of
from kohakuterrarium.llm.codex import auth
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.recovery.errors import said_words
from kohakuterrarium.llm.sign_in.failure import SignInFailed
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.outside.clients import async_client
from kohakuterrarium.utils.outside.refused import unreached

httpx = deferred_module("httpx")

logger = get_logger(__name__)

SERVICE = "ChatGPT"


async def exchange_code(code: str, verifier: str, redirect_uri: str) -> CodexTokens:
    """Exchange ``code`` for tokens and save them."""
    answer = await post(
        "/oauth/token",
        data={
            "grant_type": "authorization_code",
            "client_id": auth.CLIENT_ID,
            "code": code,
            "redirect_uri": redirect_uri,
            "code_verifier": verifier,
        },
    )
    if answer.status_code != 200:
        logger.warning("Codex token exchange refused", status=answer.status_code)
        raise refused(answer)
    try:
        data = answer.json()
        tokens = CodexTokens(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token", ""),
            expires_at=time.time() + int(data.get("expires_in", 3600)),
            id_token=data.get("id_token", ""),
        )
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise SignInFailed("no_code", service=SERVICE) from error
    try:
        tokens.save()
    except OSError as error:
        raise SignInFailed("not_saved", str(error), service=SERVICE) from error
    logger.info("Codex sign-in finished")
    return tokens


async def post(path: str, **request: object) -> "httpx.Response":
    """POST to the login server; raises ``SignInFailed`` when it is out of reach."""
    try:
        async with async_client(timeout=30) as client:
            return await client.post(f"{auth.ISSUER}{path}", **request)
    except httpx.TransportError as error:
        said = str(error) or type(error).__name__
        told = unreached(error, auth.ISSUER, SERVICE).plain() if way_of(error) else ""
        raise SignInFailed("unreachable", said, service=SERVICE, told=told) from error


def refused(answer: "httpx.Response") -> SignInFailed:
    """The failure behind an answer that is not a success."""
    said = f"HTTP {answer.status_code}"
    try:
        body = answer.json()
        error = body.get("error")
        if isinstance(error, dict):
            reason = error.get("message") or error.get("code")
        else:
            reason = body.get("error_description") or error
    except (ValueError, AttributeError):
        reason = said_words(answer.text)
    return SignInFailed(
        "refused",
        f"{said}: {reason}" if reason else said,
        service=SERVICE,
        response=answer,
    )


__all__ = ["SERVICE", "exchange_code", "post", "refused"]
