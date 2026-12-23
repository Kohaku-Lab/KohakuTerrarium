"""
Authenticate Codex access through browser PKCE or device-code OAuth flows.

Standalone loading prefers the KohakuTerrarium cache and then the Codex CLI
cache; worker mode delegates local-first and host-fallback resolution.
"""

import asyncio
import base64
import hashlib
import json
import os
import secrets
import time
import webbrowser
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Event as ThreadEvent
from threading import Thread
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.private import restrict_to_owner, write_private_text
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_refresh_lock = asyncio.Lock()

ISSUER = "https://auth.openai.com"
AUTH_URL = f"{ISSUER}/oauth/authorize"
TOKEN_URL = f"{ISSUER}/oauth/token"
DEVICE_USERCODE_URL = f"{ISSUER}/api/accounts/deviceauth/usercode"
DEVICE_TOKEN_URL = f"{ISSUER}/api/accounts/deviceauth/token"
DEVICE_VERIFY_URL = f"{ISSUER}/codex/device"
CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann"
REDIRECT_PORT = 1455
REDIRECT_URI = f"http://localhost:{REDIRECT_PORT}/auth/callback"
CALLBACK_THREAD = "codex-login-callback"
# how soon the callback server notices that the sign-in was left
CALLBACK_POLL_SECONDS = 0.25
LOGIN_TIMEOUT_SECONDS = 300
DEVICE_REDIRECT_URI = f"{ISSUER}/deviceauth/callback"
SCOPE = "openid email profile offline_access"
AUDIENCE = "https://api.openai.com/v1"

# Import-time display value; live reads use :func:`login_consent.login_path`.
CODEX_CLI_TOKEN_PATH = Path.home() / ".codex" / "auth.json"


def _default_token_path() -> Path:
    """Resolve the Codex token cache against the current configuration root."""
    return config_dir() / "codex-auth.json"


# Preserve the historical display constant while live I/O honors KT_CONFIG_DIR.
DEFAULT_TOKEN_PATH = Path.home() / ".kohakuterrarium" / "codex-auth.json"


# Workers delegate local-first and host-fallback credential policy to one resolver.
_resolver: Any = None  # Callable[[], "CodexTokens | None"] | None


def register_codex_resolver(fn) -> None:
    """Install the synchronous worker credential resolver."""
    global _resolver
    _resolver = fn


def clear_codex_resolver() -> None:
    """Remove the installed token resolver if present."""
    global _resolver
    _resolver = None


# Asks the lender of a login for a new access token.
_lender: Any = None  # Callable[[], Awaitable["CodexTokens | None"]] | None


def register_codex_lender(fn) -> None:
    """Install what renews a lent login, which has no refresh token of its own."""
    global _lender
    _lender = fn


def clear_codex_lender() -> None:
    """Remove the installed lender if present."""
    global _lender
    _lender = None


@dataclass
class CodexTokens:
    """OAuth credentials and account identity used by the Codex backend."""

    access_token: str
    refresh_token: str
    expires_at: float = 0.0
    id_token: str = ""
    account_id: str = ""

    def is_expired(self) -> bool:
        """Check if the access token is expired (with 60s safety buffer)."""
        return time.time() >= self.expires_at - 60

    def save(self, path: Path | None = None) -> None:
        """Persist tokens to disk."""
        p = path or _default_token_path()
        write_private_text(
            p,
            json.dumps(
                {
                    "access_token": self.access_token,
                    "refresh_token": self.refresh_token,
                    "expires_at": self.expires_at,
                    "id_token": self.id_token,
                    "account_id": self.account_id,
                }
            ),
        )
        logger.debug("Tokens saved", path=str(p))

    @classmethod
    def load(cls, path: Path | None = None) -> "CodexTokens | None":
        """Load flat or Codex CLI credentials from the selected credential source."""
        if path is None and _resolver is not None:
            try:
                tokens = _resolver()
            except Exception:  # pragma: no cover - resolver failures are external
                logger.exception("codex resolver raised; treating as miss")
                tokens = None
            if isinstance(tokens, CodexTokens) and tokens.access_token:
                return tokens
            return None
        if path is not None:
            candidates = [path]
        else:
            candidates = [_default_token_path()]
            if login_consent.allowed(login_consent.CODEX_CLI):
                candidates.append(login_consent.login_path(login_consent.CODEX_CLI))
        for p in candidates:
            if p and p.exists():
                if p == _default_token_path():
                    restrict_to_owner(p)
                try:
                    data = json.loads(p.read_text())
                    tokens = cls._from_dict(data)
                    if tokens and tokens.access_token:
                        logger.info("Tokens loaded", path=str(p))
                        return tokens
                except Exception as e:
                    logger.warning("Failed to load tokens", path=str(p), error=str(e))
        return None

    @classmethod
    def _from_dict(cls, data: dict) -> "CodexTokens | None":
        if isinstance(data.get("tokens"), dict):
            t = data["tokens"]
            # The CLI records refresh time, so infer its one-hour access-token window.
            expires_at = cls._parse_expires_at(data.get("last_refresh"))
            return cls(
                access_token=t.get("access_token", ""),
                refresh_token=t.get("refresh_token", ""),
                expires_at=expires_at,
                id_token=t.get("id_token", ""),
                account_id=t.get("account_id", ""),
            )
        return cls(
            access_token=data.get("access_token", ""),
            refresh_token=data.get("refresh_token", ""),
            expires_at=float(data.get("expires_at", 0) or 0),
            id_token=data.get("id_token", ""),
            account_id=data.get("account_id", ""),
        )

    @staticmethod
    def _parse_expires_at(last_refresh: str | None) -> float:
        """Convert the CLI refresh timestamp to its approximate expiry epoch."""
        if not last_refresh:
            return 0.0
        try:
            return (
                datetime.fromisoformat(last_refresh.replace("Z", "+00:00")).timestamp()
                + 3600
            )
        except Exception:
            return 0.0


def _generate_pkce() -> tuple[str, str]:
    """Generate a PKCE verifier and S256 challenge."""
    code_verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(code_verifier.encode()).digest()
    code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return code_verifier, code_challenge


def _build_auth_url(code_challenge: str, state: str) -> str:
    """Construct the OAuth authorization URL with PKCE parameters."""
    params = {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": SCOPE,
        "audience": AUDIENCE,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "state": state,
    }
    return f"{AUTH_URL}?{urlencode(params)}"


def _is_headless() -> bool:
    """Detect if running in a headless environment (no display)."""
    if os.environ.get("SSH_CLIENT") or os.environ.get("SSH_TTY"):
        return True
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        # No display on Linux
        if os.name != "nt":  # Not Windows
            return True
    return False


class _OAuthCallbackHandler(BaseHTTPRequestHandler):
    """Capture the localhost OAuth redirect parameters."""

    # a connection opened ahead and never used gives way to the next one
    timeout = 5

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        server: Any = self.server
        if not qs.keys() & {"code", "state", "error"}:
            self.send_error(404)
            return
        server.answered = True
        server.auth_code = qs.get("code", [None])[0]
        server.callback_state = qs.get("state", [None])[0]
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(
            b"<html><body>"
            b"<h2>Authentication successful!</h2>"
            b"<p>You can close this tab.</p>"
            b"</body></html>"
        )

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass


async def _browser_flow(
    open_browser: bool = True, on_browser_url: "callable | None" = None
) -> CodexTokens:
    """Run PKCE login through a localhost callback, optionally opening a browser.

    ``on_browser_url`` gets the address to visit, which is printed without it.
    """
    code_verifier, code_challenge = _generate_pkce()
    state = secrets.token_urlsafe(32)
    auth_url = _build_auth_url(code_challenge, state)

    server = HTTPServer(("127.0.0.1", REDIRECT_PORT), _OAuthCallbackHandler)
    server.auth_code = None  # type: ignore[attr-defined]
    server.callback_state = None  # type: ignore[attr-defined]
    server.answered = False  # type: ignore[attr-defined]
    server.timeout = CALLBACK_POLL_SECONDS

    received = asyncio.Event()
    left = ThreadEvent()
    loop = asyncio.get_running_loop()

    def _serve() -> None:
        with server:
            while not (left.is_set() or server.answered):  # type: ignore[attr-defined]
                server.handle_request()
        if not left.is_set():
            loop.call_soon_threadsafe(received.set)

    try:
        Thread(target=_serve, name=CALLBACK_THREAD, daemon=True).start()
        if on_browser_url is not None:
            on_browser_url(auth_url)
        else:
            print("[Browser] Authentication URL:")
            print(auth_url)
            print()
        if open_browser:
            webbrowser.open(auth_url)
        await asyncio.wait_for(received.wait(), timeout=LOGIN_TIMEOUT_SECONDS)
    except asyncio.TimeoutError:
        raise RuntimeError(f"OAuth login timed out ({LOGIN_TIMEOUT_SECONDS}s)")
    finally:
        left.set()

    if server.callback_state != state:  # type: ignore[attr-defined]
        raise RuntimeError("OAuth state mismatch")
    auth_code = server.auth_code  # type: ignore[attr-defined]
    if not auth_code:
        raise RuntimeError("No authorization code received")

    return await _exchange_code(auth_code, code_verifier)


async def device_login(
    show: Callable[[str, str, int], Awaitable[None]],
) -> CodexTokens:
    """Sign in by a code the user confirms on any device, and save the login.

    ``show(url, code, seconds)`` presents the code. Raises ``TimeoutError``
    when it was not confirmed in time.
    """
    return await _device_code_flow(show, announce=False)


async def _device_code_flow(
    on_device_code: "callable | None" = None, *, announce: bool = True
) -> CodexTokens:
    """Run device-code login and report the user code before polling begins."""
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            DEVICE_USERCODE_URL,
            json={"client_id": CLIENT_ID},
        )
        resp.raise_for_status()
        data = resp.json()

    device_auth_id = data["device_auth_id"]
    user_code = data["user_code"]
    interval = int(data.get("interval", 5))
    if "expires_at" in data:
        expires_at_dt = datetime.fromisoformat(data["expires_at"])
        expires_in = max(
            60, int(expires_at_dt.astimezone(timezone.utc).timestamp() - time.time())
        )
    else:
        expires_in = int(data.get("expires_in", 900))

    if announce:
        print(f"[Device] Or visit: {DEVICE_VERIFY_URL}")
        print(f"  Code: {user_code}")
        print()
        print("Waiting for authentication (either method)...")

    # Publish before polling so interactive clients can render the login prompt.
    if on_device_code is not None:
        try:
            res = on_device_code(DEVICE_VERIFY_URL, user_code, expires_in)
            if asyncio.iscoroutine(res):
                await res
        except Exception as exc:
            logger.warning(
                "on_device_code callback raised",
                error_type=type(exc).__name__,
                error=str(exc),
            )

    deadline = time.time() + expires_in
    async with httpx.AsyncClient(timeout=30) as client:
        while time.time() < deadline:
            try:
                resp = await client.post(
                    DEVICE_TOKEN_URL,
                    json={
                        "device_auth_id": device_auth_id,
                        "user_code": user_code,
                    },
                )
            except (httpx.NetworkError, httpx.TimeoutException) as exc:
                # Network failures are indistinguishable from a still-pending authorization.
                logger.debug("Device-code poll transient error", error=str(exc))
                await asyncio.sleep(interval)
                continue

            if resp.status_code == 200:
                token_data = resp.json()
                auth_code = token_data.get("authorization_code", "")
                code_verifier = token_data.get("code_verifier", "")
                if auth_code and code_verifier:
                    return await _exchange_code(
                        auth_code, code_verifier, DEVICE_REDIRECT_URI
                    )
                # Older endpoints may return tokens directly instead of an exchange code.
                if "access_token" in token_data:
                    tokens = CodexTokens(
                        access_token=token_data["access_token"],
                        refresh_token=token_data.get("refresh_token", ""),
                        expires_at=time.time() + token_data.get("expires_in", 3600),
                        id_token=token_data.get("id_token", ""),
                    )
                    tokens.save()
                    logger.info("Device code login successful")
                    return tokens
                # An incomplete success response may become usable on a later poll.
                logger.debug(
                    "Device-code poll returned 200 with no auth code; will retry"
                )
                await asyncio.sleep(interval)
                continue

            # OpenAI uses both statuses for pending user authorization.
            if resp.status_code in (403, 404):
                await asyncio.sleep(interval)
                continue

            # Rate limiting should slow polling without aborting authorization.
            if resp.status_code == 429:
                interval = min(interval + 5, 30)
                await asyncio.sleep(interval)
                continue

            # Other responses are terminal; include a bounded body for diagnostics.
            body = resp.text[:200]
            raise RuntimeError(
                f"Device code poll failed: HTTP {resp.status_code} {body}"
            )

    raise TimeoutError("Device code auth timed out")


async def _exchange_code(
    auth_code: str, code_verifier: str, redirect_uri: str = REDIRECT_URI
) -> CodexTokens:
    """Exchange an authorization code using the form encoding required by OAuth."""
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            TOKEN_URL,
            data={
                "grant_type": "authorization_code",
                "code": auth_code,
                "redirect_uri": redirect_uri,
                "client_id": CLIENT_ID,
                "code_verifier": code_verifier,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if resp.status_code != 200:
            logger.error(
                "Token exchange failed",
                status=resp.status_code,
                body=resp.text[:200],
            )
            resp.raise_for_status()
        data = resp.json()

    tokens = CodexTokens(
        access_token=data["access_token"],
        refresh_token=data.get("refresh_token", ""),
        expires_at=time.time() + int(data.get("expires_in", 3600)),
        id_token=data.get("id_token", ""),
    )
    tokens.save()
    logger.info("OAuth login successful")
    return tokens


async def oauth_login(
    on_device_code: "callable | None" = None,
    open_browser: bool = True,
    on_browser_url: "callable | None" = None,
) -> CodexTokens:
    """Race browser and device-code flows, returning the first successful login.

    Cancelling it ends both.
    """
    browser_task = asyncio.create_task(
        _browser_flow_safe(open_browser=open_browser, on_browser_url=on_browser_url)
    )
    device_task = asyncio.create_task(_device_code_flow(on_device_code=on_device_code))

    tasks = {browser_task, device_task}
    last_error: Exception | None = None

    try:
        while tasks:
            done, tasks = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                try:
                    return task.result()
                except Exception as e:
                    logger.warning("Auth flow failed", error=str(e))
                    last_error = e
                    # One unavailable flow must not prevent the alternate flow from succeeding.
    finally:
        # A flow that succeeded, or a cancelled login, leaves nothing for the other to do.
        for flow in (browser_task, device_task):
            flow.cancel()
        await asyncio.gather(browser_task, device_task, return_exceptions=True)

    raise RuntimeError(f"All authentication flows failed: {last_error}")


async def _browser_flow_safe(
    open_browser: bool = True, on_browser_url: "callable | None" = None
) -> CodexTokens:
    """Translate local browser setup failures into an unavailable-flow error."""
    try:
        return await _browser_flow(
            open_browser=open_browser, on_browser_url=on_browser_url
        )
    except OSError as e:
        # Binding may fail when the callback port is occupied or reserved.
        logger.debug("Browser flow unavailable", error=str(e))
        raise RuntimeError(f"Browser flow unavailable: {e}") from e


async def refresh_tokens(tokens: CodexTokens) -> CodexTokens:
    """Refresh an expired access token using the refresh token, or its lender."""
    if not tokens.refresh_token:
        if _lender is not None:
            lent = await _lender()
            if lent is None:
                raise LLMNotConfiguredError(
                    "The host has no valid Codex login to lend to this machine. "
                    "Sign in on the host (kt login codex), then choose the model again."
                )
            return lent
        raise RuntimeError("No refresh token available - please re-authenticate")

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            TOKEN_URL,
            data={
                "client_id": CLIENT_ID,
                "grant_type": "refresh_token",
                "refresh_token": tokens.refresh_token,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        resp.raise_for_status()
        data = resp.json()

    new_tokens = CodexTokens(
        access_token=data["access_token"],
        refresh_token=data.get("refresh_token", tokens.refresh_token),
        expires_at=time.time() + int(data.get("expires_in", 3600)),
        # Refresh responses may omit identity data even though it remains valid.
        id_token=data.get("id_token") or tokens.id_token,
        account_id=tokens.account_id,
    )
    new_tokens.save()
    logger.info("Tokens refreshed")
    return new_tokens


async def valid_subscription_tokens() -> CodexTokens:
    """Read the current subscription login without starting an interactive flow."""
    tokens = await asyncio.to_thread(CodexTokens.load)
    if tokens is None:
        raise LLMNotConfiguredError(
            "Codex subscription is not connected. Run: kt login codex."
            + login_consent.unread_hint("codex")
        )
    if tokens.is_expired():
        tokens = await refresh_subscription_tokens(tokens)
    return tokens


async def refresh_subscription_tokens(stale: CodexTokens) -> CodexTokens:
    """Adopt a newer login another process saved, else refresh ``stale``."""
    async with _refresh_lock:
        current = await asyncio.to_thread(CodexTokens.load)
        if (
            current is not None
            and not current.is_expired()
            and current.access_token != stale.access_token
        ):
            return current
        try:
            return await refresh_tokens(stale)
        except Exception as exc:
            raise LLMNotConfiguredError(
                "Codex subscription login expired. Run: kt login codex"
            ) from exc
