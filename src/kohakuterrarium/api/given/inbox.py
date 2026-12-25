"""What an account was given: ``users/<id>/given.json`` (requires blocking).

It says of each copy who gave it and whether the account has seen that. The copies
themselves are ordinary sessions of the account.
"""

import threading
import time
from collections.abc import Callable, Collection
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from kohakuterrarium.errors import ConflictError
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.atomic import (
    read_json,
    read_json_to_change,
    write_json,
)
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy

# So many of the last copies are told of; the sessions stay.
KEPT = 300
_LOCK_SECONDS = 10.0
_lock = threading.Lock()


def inbox_path(user_id: int) -> Path:
    """The file that says what ``user_id`` was given."""
    return config_dir() / "users" / str(int(user_id)) / "given.json"


def _rows(document: Any) -> list[dict[str, Any]]:
    rows = document.get("given") if isinstance(document, dict) else None
    return [row for row in rows or () if isinstance(row, dict)]


def given_to(user_id: int) -> list[dict[str, Any]]:
    """What the account was given, the last first."""
    return _rows(read_json(inbox_path(user_id)))[::-1]


def _change(user_id: int, change: Callable[[list], list]) -> None:
    path = inbox_path(user_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = FileLock(path.with_name(f"{path.name}.lock"))
    until = time.monotonic() + _LOCK_SECONDS
    with _lock:
        while True:
            try:
                lock.acquire()
                break
            except FileLockBusy as exc:
                if time.monotonic() > until:
                    raise ConflictError(f"{path.name} is in use") from exc
                time.sleep(0.02)
        try:
            rows = change(_rows(read_json_to_change(path)))
            write_json(path, {"given": rows[-KEPT:]})
        finally:
            lock.release()


def tell_of(
    user_id: int,
    *,
    kind: str,
    session: str,
    title: str,
    by: str,
    creature: str = "",
    pearl: str = "",
) -> dict[str, Any]:
    """Tell ``user_id`` of the copy ``session``; ``kind`` is ``session`` or ``pearl``."""
    row = {
        "id": uuid4().hex,
        "kind": kind,
        "session": session,
        "title": title,
        "by": by,
        "at": datetime.now(timezone.utc).isoformat(),
        "seen": False,
    }
    if kind == "pearl":
        row |= {"creature": creature, "pearl": pearl}
    _change(user_id, lambda rows: [*rows, row])
    return row


def mark_seen(user_id: int, ids: Collection[str]) -> None:
    """The account has seen that it was given the copies ``ids``."""

    def seen(rows: list) -> list:
        return [row | {"seen": True} if row.get("id") in ids else row for row in rows]

    _change(user_id, seen)


__all__ = ["given_to", "inbox_path", "mark_seen", "tell_of"]
