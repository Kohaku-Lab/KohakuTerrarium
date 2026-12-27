"""Codex OAuth — login flow, status, usage snapshot.

Wraps :mod:`kohakuterrarium.llm.codex.sign_in` and
:mod:`kohakuterrarium.llm.codex.rate_limits`. The CLI uses
:func:`run_login_blocking` (sync wrapper around the async oauth flow);
the HTTP layer uses :func:`login_async` directly.
"""

import asyncio
import time
import uuid
from typing import Any
from urllib.parse import parse_qs, urlsplit

from kohakuterrarium.llm.codex.auth import (
    BorrowedLoginError,
    CodexTokens,
    LoginExpiredError,
    _default_token_path,
    refresh_tokens,
    renewal_fault,
)
from kohakuterrarium.llm.codex.rate_limits import get_cached as _get_cached_usage
from kohakuterrarium.llm.codex.sign_in.exchange import SERVICE
from kohakuterrarium.llm.codex.sign_in.flow import oauth_login
from kohakuterrarium.llm.discovery.cache import invalidate_discovery
from kohakuterrarium.llm.profiles.resolve import default_stays
from kohakuterrarium.llm.sign_in.failure import CODE_WARNING, SignInFailed
from kohakuterrarium.studio.identity.codex.account import (
    consume_reset_credit,
    fetch_usage,
    list_reset_credits,
)
from kohakuterrarium.utils.async_utils import end_tasks
from kohakuterrarium.utils.config_dir import to_run
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.logging import get_logger

httpx = deferred_module("httpx")
code_of_address = deferred("kohakuterrarium.llm.sign_in.callback:code_of_address")
translated = deferred("kohakuterrarium.core.config.words:translated")

logger = get_logger(__name__)

_EMPTY_RESET_CREDITS: dict[str, Any] = {"available_count": None, "credits": []}


async def login_async(
    on_device_code=None,
    open_browser: bool = True,
    on_browser_url=None,
    way: str = "",
) -> dict[str, Any]:
    """Run the Codex sign-in and return its status and token expiry.

    The parameters are those of :func:`oauth_login`. A caller that shows the page
    itself turns ``open_browser`` off. Cancelling it ends the login.
    """
    with default_stays():
        tokens = await oauth_login(
            way=way,
            on_device_code=on_device_code,
            open_browser=open_browser,
            on_browser_url=on_browser_url,
        )
    invalidate_discovery()
    return {"status": "ok", "expires_at": tokens.expires_at}


def _print_page(url: str) -> None:
    print("Sign in with your ChatGPT account in the browser that opens now.")
    print("If none opens, go to this address:")
    print()
    print(url)
    print()
    code = to_run("kt login codex --device-auth")
    print(f"Browser on another computer? Use: {code}")
    print("Waiting for you to finish there (Ctrl+C cancels)...", flush=True)


def _print_code(url: str, code: str, seconds: int) -> None:
    print("Sign in with your ChatGPT account on any device:")
    print()
    print(f"  1. Open  {url}")
    print(f"  2. Enter {code}  (valid for {seconds // 60} minutes)")
    print()
    print(CODE_WARNING)
    print("Waiting for you to finish there (Ctrl+C cancels)...", flush=True)


async def _login_by_address() -> None:
    """Sign in on the page of a browser elsewhere, for an account that has no codes."""
    pasted = asyncio.get_running_loop().create_future()

    async def read(state: str) -> None:
        while not pasted.done():
            typed = await asyncio.to_thread(input, "Address: ")
            try:
                pasted.set_result(code_of_address(typed, state, SERVICE))
            except ValueError:
                print("This is another page. The right address contains code=.")
            except SignInFailed as failed:
                pasted.set_exception(failed)

    async def show(url: str) -> None:
        print(
            "ChatGPT offers this account no code. Sign in with a browser on any device:"
        )
        print()
        print(url)
        print()
        print(
            "Then the browser goes to a page that does not open. Copy its whole address"
        )
        print("and paste it here.", flush=True)
        [state] = parse_qs(urlsplit(url).query)["state"]
        reading.append(asyncio.create_task(read(state)))

    reading: list[asyncio.Task[None]] = []
    try:
        await oauth_login(way="paste", on_browser_url=show, pasted=pasted)
    finally:
        await end_tasks(*reading)


async def _login(way: str) -> None:
    try:
        await oauth_login(
            way=way, on_browser_url=_print_page, on_device_code=_print_code
        )
    except SignInFailed as failed:
        if failed.kind != "code_off":
            raise
        await _login_by_address()


def run_login_blocking(way: str = "") -> int:
    """Sign in on the terminal and return the CLI exit code."""
    existing = CodexTokens.load()
    if existing and not existing.is_expired():
        print("Already authenticated (tokens valid).")
        path = existing.source or _default_token_path()
        print(f"Token path: {path}")
        answer = input("Re-authenticate? [y/N]: ").strip().lower()
        if answer != "y":
            return 0

    try:
        with default_stays():
            asyncio.run(_login(way))
        print()
        print("Signed in.")
        print(f"Tokens saved to: {_default_token_path()}")
        return 0
    except KeyboardInterrupt:
        print("\nCancelled")
        return 0
    except Exception as e:
        print(f"Not signed in: {translated(str(e))}")
        return 1


def get_status() -> dict[str, Any]:
    """Return ``{authenticated, expired?}`` for the current Codex tokens."""
    tokens = CodexTokens.load()
    if not tokens:
        return {"authenticated": False}
    return {"authenticated": True, "expired": tokens.is_expired()}


# The faults of a login that no waiting repairs.
_ENDED = (LoginExpiredError, BorrowedLoginError)


def _no_usage(status: str) -> dict[str, Any]:
    return {
        "status": status,
        "source": "live",
        "captured_at": None,
        "snapshots": [],
        "promo_message": None,
        "reset_credits": dict(_EMPTY_RESET_CREDITS),
    }


async def _renewed(tokens: CodexTokens) -> CodexTokens:
    """The login renewed; a failure says whether a new sign-in is the only way on."""
    try:
        return await refresh_tokens(tokens)
    except Exception as error:
        raise renewal_fault(error) from error


async def _fetch_renewed(tokens: CodexTokens) -> tuple[CodexTokens, dict[str, Any]]:
    """The usage, with a login that is renewed once when the service refuses its token."""
    try:
        return tokens, await fetch_usage(tokens)
    except httpx.HTTPStatusError as refused:
        if refused.response.status_code != 401:
            raise
    tokens = await _renewed(tokens)
    return tokens, await fetch_usage(tokens)


async def get_usage_async() -> dict[str, Any]:
    """Return the host account's Codex rate-limit and credit snapshot.

    A live WHAM request is authoritative and does not consume a model round.
    The passive header/SSE cache is used only when the live request fails.
    ``source`` identifies which path produced the response. The status is ``ok``,
    ``no_data_yet``, ``not_logged_in``, or ``auth_expired`` when only a new sign-in helps.
    """
    tokens = CodexTokens.load()
    if not tokens:
        return _no_usage("not_logged_in")
    if tokens.is_expired():
        try:
            tokens = await _renewed(tokens)
        except _ENDED:
            return _no_usage("auth_expired")

    try:
        tokens, usage = await _fetch_renewed(tokens)
    except _ENDED:
        return _no_usage("auth_expired")
    except Exception as exc:
        logger.warning(
            "Codex live usage fetch failed; using passive cache", error=str(exc)
        )
        return _cached_usage_response()

    reset_credits = await list_reset_credits(
        tokens, fallback_count=usage.get("available_count")
    )
    cached = _get_cached_usage()
    return {
        "status": "ok",
        "source": "live",
        "captured_at": time.time(),
        "snapshots": usage["snapshots"],
        "promo_message": cached.promo_message if cached else None,
        "reset_credits": reset_credits,
    }


def _cached_usage_response() -> dict[str, Any]:
    """Fallback payload built from the passive rate-limit header cache."""
    cached = _get_cached_usage()
    if cached is None or cached.is_empty():
        return {
            "status": "no_data_yet",
            "source": "cache",
            "captured_at": None,
            "snapshots": [],
            "promo_message": None,
            "reset_credits": dict(_EMPTY_RESET_CREDITS),
        }
    return {
        "status": "ok",
        "source": "cache",
        "captured_at": cached.captured_at,
        "snapshots": [snap.to_dict() for snap in cached.snapshots],
        "promo_message": cached.promo_message,
        "reset_credits": dict(_EMPTY_RESET_CREDITS),
    }


async def consume_reset_credit_async(
    idempotency_key: str | None = None,
    credit_id: str | None = None,
) -> dict[str, Any]:
    """Redeem a host-account reset credit and return its outcome and key.

    A generated key keeps a caller-initiated redemption idempotent across
    transport retries. Missing authentication raises :class:`PermissionError`
    so route adapters can map the failure to HTTP 401.
    """
    tokens = CodexTokens.load()
    if not tokens:
        raise PermissionError("Codex account is not authenticated")
    if tokens.is_expired():
        tokens = await refresh_tokens(tokens)
    key = idempotency_key or uuid.uuid4().hex
    outcome = await consume_reset_credit(tokens, key, credit_id)
    return {"outcome": outcome, "idempotency_key": key}
