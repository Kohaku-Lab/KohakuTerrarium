"""The login file of the Codex CLI, kept fresh for the CLI and KT together.

A refresh token works once, so a renewed login goes back to the file it came
from: the CLI's own format, every other field as it was. All functions block.
"""

import errno
import json
import os
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.atomic import read_all, write_atomic
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# The CLI holds this file, beside its login, while it writes.
CLI_LOCK_NAME = "auth.lock"
CLI_LOCK_SECONDS = 5.0
RENEWAL_LOCK_SECONDS = 60.0
WRITE_SECONDS = 5.0
_POLL_SECONDS = 0.05


def read_document(path: Path) -> dict[str, Any] | None:
    """The CLI's login file, or None when it is missing or not a login file."""
    for _ in range(3):
        try:
            data = json.loads(read_all(path, encoding="utf-8"))
        except OSError:
            return None
        except ValueError:
            # An older CLI writes the file in place.
            time.sleep(_POLL_SECONDS)
            continue
        return data if isinstance(data, dict) else None
    return None


@contextmanager
def renewal() -> Iterator[None]:
    """Let one KT process at a time renew the CLI's login."""
    lock = FileLock(config_dir() / "codex-cli-login.lock")
    if not _acquire(lock, RENEWAL_LOCK_SECONDS):
        raise TimeoutError("another KT process is still renewing the login")
    try:
        yield
    finally:
        lock.release()


def check_writable(path: Path) -> None:
    """Raise :class:`OSError` when a renewed login could not be written back."""
    target = real_path(path)
    if not os.access(target, os.W_OK):
        raise PermissionError(errno.EACCES, "the file is read-only", str(target))
    if os.name == "posix" and target.stat().st_nlink > 1:
        raise OSError(errno.EMLINK, "the file has a second hard link", str(target))
    with tempfile.TemporaryFile(dir=target.parent):
        pass


def token_endpoint(path: Path, url: str, client_id: str) -> tuple[str, str]:
    """Where and as which client the login is renewed; the arguments by default."""
    tokens = (read_document(path) or {}).get("tokens")
    issued = tokens.get("oauth_provenance") if isinstance(tokens, dict) else None
    if not isinstance(issued, dict):
        return url, client_id
    issuer = str(issued.get("issuer") or "").rstrip("/")
    return (
        f"{issuer}/oauth/token" if issuer else url,
        str(issued.get("client_id") or client_id),
    )


def write_back(path: Path, spent: str, renewed: dict[str, str]) -> bool:
    """Put ``renewed`` in the place of the login with the refresh token ``spent``.

    Returns False, with the file untouched, when that login is no longer there.
    """
    lock = FileLock(path.parent / CLI_LOCK_NAME, note_holder=False)
    try:
        held = _acquire(lock, CLI_LOCK_SECONDS)
    except OSError:
        held = False
    if not held:
        logger.warning("Writing the login of the Codex CLI without its lock")
    try:
        document = read_document(path)
        login = _login_with(document, spent)
        if login is None:
            return False
        login["tokens"].update(renewed)
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        login["last_refresh"] = now.isoformat(timespec="microseconds") + "Z"
        _write(path, json.dumps(document, ensure_ascii=False, indent=2))
        return True
    finally:
        lock.release()


def _login_with(
    document: dict[str, Any] | None, refresh_token: str
) -> dict[str, Any] | None:
    """The active or saved login that holds ``refresh_token``."""
    if document is None:
        return None
    others = document.get("other_sessions")
    for login in [document, *(others if isinstance(others, list) else [])]:
        tokens = login.get("tokens") if isinstance(login, dict) else None
        if isinstance(tokens, dict) and tokens.get("refresh_token") == refresh_token:
            return login
    return None


def _write(path: Path, text: str) -> None:
    target = real_path(path)
    data = text.encode("utf-8")
    deadline = time.monotonic() + WRITE_SECONDS
    while True:
        try:
            write_atomic(target, data, keep_access=True)
            return
        except OSError as e:
            if e.errno in (errno.EBUSY, errno.EXDEV):
                # A file mounted by itself, as in a container, cannot be replaced.
                target.write_bytes(data)
                return
            if time.monotonic() >= deadline:
                raise
            time.sleep(_POLL_SECONDS)


def _acquire(lock: FileLock, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while True:
        try:
            lock.acquire()
            return True
        except FileLockBusy:
            if time.monotonic() >= deadline:
                return False
            time.sleep(_POLL_SECONDS)


__all__ = ["check_writable", "read_document", "renewal", "token_endpoint", "write_back"]
