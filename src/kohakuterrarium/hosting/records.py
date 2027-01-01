"""Blocking JSON record I/O and serialized lifecycle commands."""

import json
import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.utils.file import atomic
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy

# Carries the endpoint's secret for a client that keeps it out of its URL.
SECRET_HEADER = "KT-MCP-Secret"
# In the ASGI scope: which client a request came from, where several are told apart.
CALLER_SCOPE_KEY = "kohakuterrarium.caller"


def workspace_identity(path: Path) -> str:
    return os.path.normcase(str(path.expanduser().resolve()))


def https_origin(value: str) -> str:
    parsed = urlsplit(value)
    parsed.port  # Reject malformed or out-of-range ports before saving.
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("public origin must be HTTPS without path or credentials")
    return "https://" + parsed.netloc.lower()


def write_json(path: Path, data: dict) -> None:
    """Atomic replacement; a failed write never truncates an existing record."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    atomic.write_json(path, data)


def read_json(path: Path) -> Any:
    """Read a JSON record; raises for one that is missing or cannot be read."""
    return json.loads(atomic.read_all(path, encoding="utf-8"))


@contextmanager
def lifecycle_command(lock: FileLock):
    deadline = time.monotonic() + 40
    while True:
        try:
            lock.acquire()
            break
        except FileLockBusy:
            if time.monotonic() >= deadline:
                raise RuntimeError(
                    "Another MCP lifecycle command is still running; retry"
                ) from None
            time.sleep(0.1)
    try:
        yield
    finally:
        lock.release()
