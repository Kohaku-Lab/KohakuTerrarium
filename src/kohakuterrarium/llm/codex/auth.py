"""
Authenticate Codex access through browser PKCE or device-code OAuth flows.

Standalone loading prefers the KohakuTerrarium cache and then the Codex CLI
cache; worker mode delegates local-first and host-fallback resolution.
"""

import asyncio
import base64
import hashlib
import json
import secrets
import time
import webbrowser
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Event as ThreadEvent
from threading import Thread
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.llm.codex import cli_login
from kohakuterrarium.llm.codex.claims import end_of_token
from kohakuterrarium.llm.profiles import changes, login_consent
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.private import restrict_to_owner, write_private_text
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_refresh_lock = asyncio.Lock()

# One renewal of the CLI's login at a time; a cancelled turn does not break it off.
_cli_renewals = ThreadPoolExecutor(1, thread_name_prefix="codex-cli-login")
# How long a refused renewal looks for the login that the CLI got instead.
NEWER_LOGIN_SECONDS = 3.0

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


class BorrowedLoginError(LLMNotConfiguredError):
    """The login of the Codex CLI cannot be used or kept fresh any more."""


@dataclass
class CodexTokens:
    """OAuth credentials and account identity used by the Codex backend.

    ``source`` is the Codex CLI's file when the login belongs to the CLI.
    """

    access_token: str
    refresh_token: str
    expires_at: float = 0.0
    id_token: str = ""
    account_id: str = ""
    source: Path | None = field(default=None, compare=False)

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
        changes.note()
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
                        if path is None and p != _default_token_path():
                            tokens.source = p
                        logger.info("Tokens loaded", path=str(p))
                        return tokens
                except Exception as e:
                    logger.warning("Failed to load tokens", path=str(p), error=str(e))
        return None

    @classmethod
    def _from_dict(cls, data: dict) -> "CodexTokens | None":
        if isinstance(data.get("tokens"), dict):
            t = data["tokens"]
            access_token = t.get("access_token") or ""
            return cls(
                access_token=access_token,
                refresh_token=t.get("refresh_token") or "",
                expires_at=end_of_token(access_token)
                or cls._parse_expires_at(data.get("last_refresh")),
                id_token=t.get("id_token") or "",
                account_id=t.get("account_id") or "",
            )
        access_token = data.get("access_token", "")
        return cls(
            access_token=access_token,
            refresh_token=data.get("refresh_token", ""),
            expires_at=end_of_token(access_token)
            or float(data.get("expires_at", 0) or 0),
            id_token=data.get("id_token", ""),
            account_id=data.get("account_id", ""),
        )

    @staticmethod
    def _parse_expires_at(last_refresh: str | None) -> float:
        """Guess the end of an access token that does not state it itself."""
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

    if tokens.source is not None:
        renewal = _cli_renewals.submit(_renew_cli_login, tokens, tokens.source)
        return await asyncio.wrap_future(renewal)

    cli = await asyncio.to_thread(_cli_login_behind, tokens)
    if cli is not None and not cli.is_expired():
        await asyncio.to_thread(_drop_copy, tokens)
        return cli
    try:
        return await _refresh_own(tokens)
    except httpx.HTTPStatusError as refused:
        if cli is None or not _is_refusal(refused):
            raise
    renewed = await refresh_tokens(cli)
    await asyncio.to_thread(_drop_copy, tokens)
    return renewed


async def _refresh_own(tokens: CodexTokens) -> CodexTokens:
    """Renew the login that KT keeps in its own file."""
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


def _is_refusal(error: httpx.HTTPStatusError) -> bool:
    """Whether the server refused the refresh token itself."""
    return error.response.status_code in (400, 401, 403)


def _cli_login_behind(tokens: CodexTokens) -> CodexTokens | None:
    """The CLI's login of the same account, when ``tokens`` is a copy of one.

    KT saves an account id only with a login that it read from the CLI's file.
    """
    if (
        not tokens.account_id
        or _resolver is not None
        or not login_consent.allowed(login_consent.CODEX_CLI)
    ):
        return None
    cli = _read_cli_login(login_consent.login_path(login_consent.CODEX_CLI))
    same = cli is not None and cli.account_id == tokens.account_id
    return cli if same else None


def _drop_copy(tokens: CodexTokens) -> None:
    """Remove KT's copy of the CLI's login, unless another login took its place."""
    path = _default_token_path()
    saved = CodexTokens.load(path)
    if saved is not None and saved.access_token == tokens.access_token:
        path.unlink(missing_ok=True)
        logger.info("KT uses the login of the Codex CLI in place of its copy")


def _read_cli_login(path: Path) -> CodexTokens | None:
    document = cli_login.read_document(path)
    if document is None or not isinstance(document.get("tokens"), dict):
        return None
    tokens = CodexTokens._from_dict(document)
    tokens.source = path
    return tokens if tokens.access_token else None


def _renew_cli_login(stale: CodexTokens, path: Path) -> CodexTokens:
    """The newer login in the CLI's file, else ``stale`` renewed in that file."""
    try:
        with cli_login.renewal():
            current = _read_cli_login(path)
            if current is None:
                raise _cli_problem(path, "the Codex CLI is signed out")
            changed = current.access_token != stale.access_token
            if changed and not current.is_expired():
                return current
            if not current.refresh_token:
                raise _cli_problem(path, "it has ended and cannot be renewed")
            cli_login.check_writable(path)
            return _exchange_cli_login(current, path)
    except (OSError, TimeoutError) as exc:
        raise _cli_problem(
            path, f"KT did not renew it, because it could not be saved there: {exc}"
        ) from exc


def _exchange_cli_login(current: CodexTokens, path: Path) -> CodexTokens:
    """Spend the refresh token of ``current`` and write the new login back."""
    url, client_id = cli_login.token_endpoint(path, TOKEN_URL, CLIENT_ID)
    try:
        response = httpx.post(
            url,
            data={
                "client_id": client_id,
                "grant_type": "refresh_token",
                "refresh_token": current.refresh_token,
            },
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
    except httpx.HTTPStatusError as exc:
        if not _is_refusal(exc):
            raise
        newer = _newer_cli_login(path, current)
        if newer is not None:
            return newer
        raise _cli_problem(path, "the server no longer accepts it") from exc

    renewed = {
        key: data[key]
        for key in ("access_token", "refresh_token", "id_token")
        if data.get(key)
    }
    try:
        cli_login.write_back(path, current.refresh_token, renewed)
    except OSError as exc:
        raise _cli_problem(
            path, f"it was renewed, but the new one could not be saved there: {exc}"
        ) from exc
    saved = _read_cli_login(path)
    if saved is None or saved.is_expired():
        raise _cli_problem(path, "it changed while KT renewed it")
    logger.info("The login of the Codex CLI is renewed", path=str(path))
    return saved


def _newer_cli_login(path: Path, spent: CodexTokens) -> CodexTokens | None:
    """What the CLI saved in place of ``spent``, waiting a moment for it."""
    deadline = time.monotonic() + NEWER_LOGIN_SECONDS
    while True:
        found = _read_cli_login(path)
        if (
            found is not None
            and found.refresh_token != spent.refresh_token
            and not found.is_expired()
        ):
            return found
        if time.monotonic() >= deadline:
            return None
        time.sleep(0.1)


def _cli_problem(path: Path, what: str) -> BorrowedLoginError:
    return BorrowedLoginError(
        f"KT uses the login of the Codex CLI in {path}: {what}. Sign in again "
        "with `codex login`, or give KT a login of its own with `kt login codex`."
    )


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
        except BorrowedLoginError:
            raise
        except Exception as exc:
            raise LLMNotConfiguredError(
                "Codex subscription login expired. Run: kt login codex"
            ) from exc
