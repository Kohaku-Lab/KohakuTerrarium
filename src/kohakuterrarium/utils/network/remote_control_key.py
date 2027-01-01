"""The key with which programs of this user prove themselves to its KT servers.

A command manages use from outside with it, and the VS Code extension joins the desktop
app. A request is signed with it and never carries it: the port a command asks may belong
to another program by now.
"""

import hashlib
import hmac
import os
import secrets
import time
from contextlib import suppress
from pathlib import Path

from kohakuterrarium.utils.file.private import (
    PRIVATE_MODE,
    read_private_text,
    restrict_to_owner,
)

CONTROL_HEADER = "x-kt-control"
_MIN_CHARS = 32
_VALID_SECONDS = 60


def _key_path(folder: Path) -> Path:
    return folder / "control.key"


def read_key(folder: Path) -> str | None:
    """The key in ``folder``, or None when nobody has made one."""
    try:
        return _kept_key(folder)
    except OSError:
        return None


def _kept_key(folder: Path) -> str | None:
    """:func:`read_key`, but raises ``OSError`` for a key that cannot be read."""
    try:
        key = read_private_text(_key_path(folder))
    except UnicodeDecodeError:
        return None
    return key if len(key) >= _MIN_CHARS else None


def make_key(folder: Path) -> str:
    """The key in ``folder``, made on first use and readable by its owner only.

    Raises ``OSError`` when there is one that cannot be read, or none can be made.
    """
    path = _key_path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if _kept_key(folder) is None:
        with suppress(FileNotFoundError):
            path.unlink()
        with suppress(FileExistsError):
            handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, PRIVATE_MODE)
            with os.fdopen(handle, "w", encoding="ascii") as stream:
                stream.write(secrets.token_urlsafe(32))
    restrict_to_owner(path)
    key = read_key(folder)
    if key is None:
        raise OSError(f"{path} could not be written")
    return key


def _signature(key: str, method: str, path: str, at: str) -> str:
    text = f"{method} {path} {at}"
    return hmac.new(key.encode(), text.encode(), hashlib.sha256).hexdigest()


def sign_request(folder: Path, method: str, path: str) -> dict[str, str]:
    """The header that proves a request comes from a command of this user."""
    at = str(int(time.time()))
    return {CONTROL_HEADER: f"{at}.{_signature(make_key(folder), method, path, at)}"}


def sign_join(folder: Path, port: int) -> str | None:
    """What lets a program of this user into the desktop app's server on ``port``, once.

    None when no server made a key yet.
    """
    if (key := read_key(folder)) is None:
        return None
    at, nonce = str(int(time.time())), secrets.token_urlsafe(18)
    text = f"kt-join {port} {at} {nonce}"
    signature = hmac.new(key.encode(), text.encode(), hashlib.sha256).hexdigest()
    return f"{at}.{nonce}.{signature}"


def is_signed(folder: Path, header: str, method: str, path: str) -> bool:
    """Whether ``header`` was made with the key in ``folder`` for this request, just now."""
    at, _, signature = header.partition(".")
    if not (at.isascii() and at.isdigit() and len(at) < 12 and signature.isascii()):
        return False
    key = read_key(folder)
    if key is None or abs(time.time() - int(at)) > _VALID_SECONDS:
        return False
    return hmac.compare_digest(signature, _signature(key, method, path, at))


__all__ = [
    "CONTROL_HEADER",
    "is_signed",
    "make_key",
    "read_key",
    "sign_join",
    "sign_request",
]
