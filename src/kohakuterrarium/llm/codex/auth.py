"""
Keep and renew the Codex login; ``sign_in/`` gets a new one.

Standalone loading prefers the KohakuTerrarium cache and then the Codex CLI
cache; worker mode delegates local-first and host-fallback resolution.
"""

import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import LLMError, LLMNotConfiguredError
from kohakuterrarium.llm.codex import cli_login
from kohakuterrarium.llm.codex.claims import account_id_from_id_token, end_of_token
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.utils.config_dir import config_dir, to_run
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.file.atomic import read_all
from kohakuterrarium.utils.file.private import restrict_to_owner, write_private_text
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.outside.clients import async_client, client

httpx = deferred_module("httpx")

logger = get_logger(__name__)

_refresh_lock = asyncio.Lock()

# One renewal of the CLI's login at a time; a cancelled turn does not break it off.
_cli_renewals = ThreadPoolExecutor(1, thread_name_prefix="codex-cli-login")
# How long a refused renewal looks for the login that the CLI got instead.
NEWER_LOGIN_SECONDS = 3.0

ISSUER = "https://auth.openai.com"
TOKEN_URL = f"{ISSUER}/oauth/token"
CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann"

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


class LoginExpiredError(LLMNotConfiguredError):
    """The sign-in server refuses to renew the login, so only a new sign-in helps."""

    refusal = {"kind": "expired"}

    def __init__(self) -> None:
        super().__init__(
            "The Codex sign-in has expired. Sign in again: Settings > Models, "
            f"or {to_run('kt login codex', chr(39))}."
        )


class LoginServiceError(LLMError, ConnectionError):
    """The sign-in server did not answer, so the login could not be renewed yet."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.refusal = {"kind": "away", "note": message}


@dataclass
class CodexTokens:
    """OAuth credentials and account identity used by the Codex backend.

    ``source`` is the Codex CLI's file when the login belongs to the CLI, and
    ``account_id`` what that file says; a request names :attr:`account`.
    """

    access_token: str
    refresh_token: str
    expires_at: float = 0.0
    id_token: str = ""
    account_id: str = ""
    source: Path | None = field(default=None, compare=False)

    @property
    def account(self) -> str:
        """The ChatGPT account of the login, "" when it does not say."""
        return self.account_id or account_id_from_id_token(self.id_token)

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
                    data = json.loads(read_all(p, encoding="utf-8"))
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
        raise LoginExpiredError()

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
    async with async_client(timeout=30) as client:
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


def renewal_fault(error: Exception) -> LLMError:
    """What a failed :func:`refresh_tokens` means: wait for the server, or sign in."""
    if isinstance(error, LLMNotConfiguredError):
        return error
    status = getattr(getattr(error, "response", None), "status_code", 0)
    why = str(error).split("\n")[0] or type(error).__name__
    if isinstance(error, httpx.TransportError) or status == 429 or status >= 500:
        return LoginServiceError(
            f"The Codex sign-in has to be renewed, but its server does not answer: {why}"
        )
    if status in (400, 401):
        return LoginExpiredError()
    return LLMNotConfiguredError(
        f"The Codex sign-in has expired and could not be renewed ({why}). "
        f"Sign in with {to_run('kt login codex', chr(39))} or in the web UI's settings."
    )


def _is_refusal(error: "httpx.HTTPStatusError") -> bool:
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
        with client(timeout=30) as asking:
            response = asking.post(
                url,
                data={
                    "client_id": client_id,
                    "grant_type": "refresh_token",
                    "refresh_token": current.refresh_token,
                },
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
        "with `codex login`, or give KT a login of its own with "
        f"{to_run('kt login codex', '`')}."
    )


async def valid_subscription_tokens() -> CodexTokens:
    """Read the current subscription login without starting an interactive flow."""
    tokens = await asyncio.to_thread(CodexTokens.load)
    if tokens is None:
        raise LLMNotConfiguredError(
            f"Codex subscription is not connected. Run: {to_run('kt login codex')}."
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
        except LLMNotConfiguredError:
            raise
        except Exception as exc:
            # Another process may have renewed it in the meantime.
            current = await asyncio.to_thread(CodexTokens.load)
            if (
                current is not None
                and not current.is_expired()
                and current.access_token != stale.access_token
            ):
                return current
            raise renewal_fault(exc) from exc
