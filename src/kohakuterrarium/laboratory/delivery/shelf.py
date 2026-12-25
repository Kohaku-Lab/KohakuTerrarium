"""Waiting messages on disk, so that the next process sends them on."""

import json
import sqlite3
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

from kohakuterrarium.utils.file.computer import is_cut_off, make_folder_in
from kohakuterrarium.utils.file.hold import FileHold
from kohakuterrarium.utils.file.outlast import force_commits_to_disk
from kohakuterrarium.utils.file.share import journal_mode
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# The shelf of the host, in its session folder.
HOST_SHELF = ".kt-waiting.db"

_TABLE = """
CREATE TABLE IF NOT EXISTS waiting (
    number INTEGER PRIMARY KEY AUTOINCREMENT,
    line TEXT NOT NULL,
    message TEXT NOT NULL
)
"""


@dataclass(frozen=True)
class Shelved:
    """One message on the shelf and its place in the order."""

    number: int
    message: dict[str, Any]


class _Done(NamedTuple):
    """What one statement gave."""

    rows: list[tuple[Any, ...]]
    number: int | None


class MessageShelf:
    """The waiting messages of one machine in one SQLite file, in their order.

    Each kind of message is on a :meth:`line` of its own. A message is plain JSON data
    and stays until :meth:`take_off`, also when the process ends. The file is made for
    the first message. Every call blocks for one small read or write; one that fails is
    logged and keeps nothing, so that sending never depends on the disk. After
    :meth:`close` nothing changes any more.
    """

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self._db: sqlite3.Connection | None = None
        self._hold: FileHold | None = None
        self._closed = False
        # Whether its folder was there; it is not made in the place of one that is away.
        self._has_folder = self.path.parent.is_dir()
        self._lock = threading.RLock()

    def line(self, name: str) -> "ShelfLine":
        """The messages of one kind."""
        return ShelfLine(self, name)

    def put(self, line: str, message: Mapping[str, Any]) -> int | None:
        """Keep a message behind those that are there, and return its number."""
        if (text := _written(message)) is None:
            return None
        order = "INSERT INTO waiting (line, message) VALUES (?, ?)"
        done = self._run(order, line, text, make=True)
        return done.number if done is not None else None

    def change(self, number: int, message: Mapping[str, Any]) -> None:
        """Replace the content of a message; it keeps its place."""
        if (text := _written(message)) is not None:
            self._run("UPDATE waiting SET message = ? WHERE number = ?", text, number)

    def take_off(self, number: int) -> None:
        """Drop a message that arrived or was taken back."""
        self._run("DELETE FROM waiting WHERE number = ?", number)

    def secure(self) -> None:
        """Have what was put here outlast a power cut (requires blocking)."""
        force_commits_to_disk(self.path)

    def is_gone(self, number: int) -> bool:
        """Whether another process on the same file took a message off."""
        done = self._run("SELECT 1 FROM waiting WHERE number = ?", number)
        return done is not None and not done.rows

    def everything(self, line: str) -> list[Shelved]:
        """The messages of a line in order; one that cannot be read is left out."""
        order = "SELECT number, message FROM waiting WHERE line = ? ORDER BY number"
        done = self._run(order, line)
        found = []
        for number, text in done.rows if done is not None else ():
            try:
                found.append(Shelved(number, json.loads(text)))
            except ValueError:
                logger.warning("a waiting message cannot be read", number=number)
        return found

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._let_go()

    def _let_go(self) -> None:
        db, self._db = self._db, None
        if db is None:
            return
        try:
            self._hold.release()
            db.close()
        finally:
            self._hold.close()

    def _run(
        self, order: str, *values: Any, make: bool = False, again: bool = True
    ) -> _Done | None:
        """Run one statement; ``None`` without a file, unless ``make`` makes it.

        Its rows are read under the lock: the same statement of another thread ends it.
        """
        with self._lock:
            if self._db is not None and not self._hold.is_current():
                with suppress(OSError, sqlite3.Error):
                    self._let_go()
            if self._closed or not (self._db or make or self.path.exists()):
                return None
            try:
                if self._db is None:
                    hold = FileHold(self.path)
                    self._db, self._hold = self._opened(), hold
                    hold.take()
                cursor = self._db.execute(order, values)
                return _Done(cursor.fetchall(), cursor.lastrowid)
            except (OSError, sqlite3.Error) as exc:
                if self._db is not None and is_cut_off(exc, self.path):
                    # Its file had gone away, and may be back.
                    with suppress(OSError, sqlite3.Error):
                        self._let_go()
                    if again:
                        return self._run(order, *values, make=make, again=False)
                logger.warning(
                    "waiting messages on disk cannot be used",
                    path=str(self.path),
                    error=str(exc),
                )
                return None

    def _opened(self) -> sqlite3.Connection:
        if self._has_folder:
            make_folder_in(self.path.parent, self.path.parent)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._has_folder = True
        # The node of an account may be made in another thread than it works in.
        db = sqlite3.connect(self.path, isolation_level=None, check_same_thread=False)
        try:
            db.execute(f"PRAGMA journal_mode = {journal_mode(self.path)}")
            db.execute("PRAGMA synchronous=NORMAL")
            db.execute(_TABLE)
        except sqlite3.Error:
            db.close()
            raise
        return db


@dataclass(frozen=True)
class ShelfLine:
    """The messages of one kind on a shelf; the methods are those of the shelf."""

    shelf: MessageShelf
    name: str

    def put(self, message: Mapping[str, Any]) -> int | None:
        return self.shelf.put(self.name, message)

    def change(self, number: int, message: Mapping[str, Any]) -> None:
        self.shelf.change(number, message)

    def take_off(self, number: int) -> None:
        self.shelf.take_off(number)

    def secure(self) -> None:
        self.shelf.secure()

    def is_gone(self, number: int) -> bool:
        return self.shelf.is_gone(number)

    def everything(self) -> list[Shelved]:
        return self.shelf.everything(self.name)


@contextmanager
def host_line(session_dir: Path, name: str) -> Iterator[ShelfLine]:
    """The messages of one kind that the host with this session folder keeps."""
    shelf = MessageShelf(session_dir / HOST_SHELF)
    try:
        yield shelf.line(name)
    finally:
        shelf.close()


def _written(message: Mapping[str, Any]) -> str | None:
    try:
        return json.dumps(message, ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        logger.warning("a waiting message cannot be written", error=str(exc))
        return None


__all__ = ["HOST_SHELF", "MessageShelf", "ShelfLine", "Shelved", "host_line"]
