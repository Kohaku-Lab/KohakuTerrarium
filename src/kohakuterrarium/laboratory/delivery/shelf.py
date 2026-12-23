"""Waiting messages on disk, so that the next process sends them on."""

import json
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_TABLE = """
CREATE TABLE IF NOT EXISTS waiting (
    number INTEGER PRIMARY KEY AUTOINCREMENT,
    message TEXT NOT NULL
)
"""


@dataclass(frozen=True)
class Shelved:
    """One message on the shelf and its place in the order."""

    number: int
    message: dict[str, Any]


class MessageShelf:
    """The waiting messages of one sender in one SQLite file, in their order.

    A message is plain JSON data and stays until :meth:`take_off`, also when the
    process ends. The file is made for the first message. Every call blocks for one
    small read or write; one that fails is logged and keeps nothing, so that sending
    never depends on the disk. After :meth:`close` nothing changes any more.
    """

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self._db: sqlite3.Connection | None = None
        self._closed = False
        self._lock = threading.Lock()

    def put(self, message: dict[str, Any]) -> int | None:
        """Keep a message behind those that are there, and return its number."""
        text = json.dumps(message, ensure_ascii=False)
        done = self._run("INSERT INTO waiting (message) VALUES (?)", text, make=True)
        return done.lastrowid if done is not None else None

    def change(self, number: int, message: dict[str, Any]) -> None:
        """Replace the content of a message; it keeps its place."""
        text = json.dumps(message, ensure_ascii=False)
        self._run("UPDATE waiting SET message = ? WHERE number = ?", text, number)

    def take_off(self, number: int) -> None:
        """Drop a message that arrived or was taken back."""
        self._run("DELETE FROM waiting WHERE number = ?", number)

    def is_gone(self, number: int) -> bool:
        """Whether another process on the same file took a message off."""
        row = self._run("SELECT count(*) FROM waiting WHERE number = ?", number)
        return row is not None and row.fetchone()[0] == 0

    def everything(self) -> list[Shelved]:
        """All messages, the first one first; one that cannot be read is left out."""
        rows = self._run("SELECT number, message FROM waiting ORDER BY number")
        found = []
        for number, text in rows.fetchall() if rows is not None else ():
            try:
                found.append(Shelved(number, json.loads(text)))
            except ValueError:
                logger.warning("a waiting message cannot be read", number=number)
        return found

    def close(self) -> None:
        with self._lock:
            self._closed = True
            if self._db is not None:
                self._db.close()
                self._db = None

    def _run(self, order: str, *values: Any, make: bool = False) -> Any:
        """Run one statement; ``None`` without a file, unless ``make`` makes it."""
        with self._lock:
            if self._closed or not (self._db or make or self.path.exists()):
                return None
            try:
                if self._db is None:
                    self._db = self._opened()
                return self._db.execute(order, values)
            except (OSError, sqlite3.Error) as exc:
                logger.warning(
                    "waiting messages on disk cannot be used",
                    path=str(self.path),
                    error=str(exc),
                )
                return None

    def _opened(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # The node of an account may be made in another thread than it works in.
        db = sqlite3.connect(self.path, isolation_level=None, check_same_thread=False)
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
            db.execute(_TABLE)
        except sqlite3.Error:
            db.close()
            raise
        return db


__all__ = ["MessageShelf", "Shelved"]
