"""Read and write the Drives beside an open session file row by row (requires blocking).

A row is known by its table and primary key, whatever it says. Nothing here wakes a
Drive: only the machine that runs the session does.
"""

import json
import sqlite3
import threading
from collections.abc import Collection, Iterable
from contextlib import closing, suppress
from functools import cache
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.session.drives.migration_lock import drive_sidecar_path
from kohakuterrarium.session.drives.schema import DRIVE_SCHEMA, DRIVE_SCHEMA_VERSION
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.utils.file.computer import is_cut_off
from kohakuterrarium.utils.file.hold import FileHold
from kohakuterrarium.utils.file.share import journal_mode
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_BUSY_MS = 5000


def row_key(table: str, *of: str | int) -> str:
    """The key of the row of ``table`` whose primary key is ``of``."""
    return json.dumps([table, *of], separators=(",", ":"))


def is_drive_row(key: str) -> bool:
    """Whether ``key`` names a row of a table that is known here."""
    try:
        table, *of = json.loads(key)
        names, _others = _columns()[table]
    except (KeyError, TypeError, ValueError):
        return False
    return len(of) == len(names) and all(isinstance(one, str | int) for one in of)


@cache
def _columns() -> dict[str, tuple[tuple[str, ...], tuple[str, ...]]]:
    """Of each table with Drives, the columns of its primary key and the others."""
    found = {}
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(DRIVE_SCHEMA)
        for table in _tables(db):
            columns = db.execute(f"PRAGMA table_info({table})").fetchall()
            keyed = sorted((row for row in columns if row[5]), key=lambda row: row[5])
            others = tuple(row[1] for row in columns if not row[5])
            found[table] = (tuple(row[1] for row in keyed), others)
    return found


def _tables(db: sqlite3.Connection) -> list[str]:
    names = db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    return [name for (name,) in names if name.startswith("drive") and name != _META]


_META = "drive_meta"


class _Beside:
    """The database beside one open session file, closed with it."""

    def __init__(self, path: str) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._db: sqlite3.Connection | None = None
        self._hold: FileHold | None = None
        self._closed = False

    def __enter__(self) -> sqlite3.Connection | None:
        """The open database; None while there is no file."""
        self._lock.acquire()
        try:
            if self._closed:
                raise sqlite3.ProgrammingError(f"{self.path} is closed")
            if self._db is not None:
                self._look()
            if self._db is None and Path(self.path).exists():
                self._open()
            return self._db
        except BaseException:
            self._lock.release()
            raise

    def __exit__(self, _kind: object, error: BaseException | None, _tb: object) -> None:
        try:
            if error is not None and is_cut_off(error, self.path):
                self._let_go()
        finally:
            self._lock.release()

    def let_go(self) -> None:
        """Close the database; the next use opens it anew."""
        with self._lock:
            self._let_go()

    def _let_go(self) -> None:
        db, self._db = self._db, None
        if db is None:
            return
        try:
            with suppress(OSError, sqlite3.Error):
                self._hold.release()
                db.close()
        finally:
            self._hold.close()

    def _look(self) -> None:
        """Let a database go that no longer reaches its file."""
        if not self._hold.is_current():
            self._let_go()
            return
        try:
            self._db.execute("PRAGMA schema_version")
        except sqlite3.Error as error:
            if is_cut_off(error, self.path):
                self._let_go()

    def _open(self) -> None:
        hold = FileHold(self.path)
        try:
            db = sqlite3.connect(
                self.path, check_same_thread=False, isolation_level=None
            )
        except BaseException:
            hold.close()
            raise
        hold.take()
        self._db, self._hold = db, hold
        db.execute(f"PRAGMA busy_timeout = {_BUSY_MS}")
        db.execute("PRAGMA synchronous = NORMAL")

    def make(self) -> None:
        """Have a database with every table."""
        with self._lock:
            if self._closed:
                raise sqlite3.ProgrammingError(f"{self.path} is closed")
            if self._db is None:
                self._open()
            if set(_columns()) <= set(_tables(self._db)):
                return
            self._db.execute(f"PRAGMA journal_mode = {journal_mode(self.path)}")
            self._db.executescript(DRIVE_SCHEMA)
            self._db.execute(
                f"INSERT OR IGNORE INTO {_META}(key, value) VALUES('schema_version', ?)",
                (str(DRIVE_SCHEMA_VERSION),),
            )

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._let_go()


_beside: WeakKeyDictionary[SessionStore, _Beside] = WeakKeyDictionary()
_beside_lock = threading.Lock()


def _of(store: SessionStore) -> _Beside:
    with _beside_lock:
        found = _beside.get(store)
        if found is None:
            found = _beside[store] = _Beside(drive_sidecar_path(store.path))
            store.register_companion_closer(found.close)
    return found


def let_go_of(path: str) -> None:
    """Close what is open here on the database ``path``; the next use opens it anew.

    Two connections of one process that lost their file keep each other from it.
    """
    with _beside_lock:
        found = [beside for beside in _beside.values() if beside.path == path]
    for beside in found:
        beside.let_go()


def read_drive_rows(
    store: SessionStore, named: Collection[str] | None = None
) -> tuple[dict[str, bool], dict[str, dict[str, Any]]]:
    """Whether each of the ``named`` rows is there, and those that are; or all."""
    with _of(store) as db:
        if db is None:
            return dict.fromkeys(named or (), False), {}
        if named is None:
            rows = _every_row(db)
            return dict.fromkeys(rows, True), rows
        there = set(_tables(db))
        rows = {key: _row(db, key) for key in named if json.loads(key)[0] in there}
    rows = {key: row for key, row in rows.items() if row is not None}
    return {key: key in rows for key in named}, rows


def _every_row(db: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    found = {}
    db.execute("BEGIN")
    try:
        for table in _tables(db):
            if table not in _columns():
                continue
            names, others = _columns()[table]
            for row in db.execute(f"SELECT {_list(names + others)} FROM {table}"):
                of, values = row[: len(names)], row[len(names) :]
                found[row_key(table, *of)] = dict(zip(others, values, strict=True))
    finally:
        db.execute("COMMIT")
    return found


def _row(db: sqlite3.Connection, key: str) -> dict[str, Any] | None:
    table, *of = json.loads(key)
    names, others = _columns()[table]
    query = f"SELECT {_list(others)} FROM {table} WHERE {_match(names)}"
    row = db.execute(query, of).fetchone()
    return None if row is None else dict(zip(others, row, strict=True))


def write_drive_row(store: SessionStore, key: str, row: dict[str, Any]) -> None:
    """Keep ``row`` beside the session; one with other columns than here is left out."""
    table, *of = json.loads(key)
    names, others = _columns()[table]
    if not isinstance(row, dict) or set(row) != set(others):
        logger.debug("Drive row not taken into a copy", key=key, path=str(store.path))
        return
    beside = _of(store)
    beside.make()
    marks = _list("?" for _ in names + others)
    with beside as db:
        db.execute(
            f"INSERT OR REPLACE INTO {table}({_list(names + others)}) VALUES({marks})",
            (*of, *(row[name] for name in others)),
        )


def delete_drive_rows(store: SessionStore, keys: Iterable[str]) -> None:
    """Forget the rows ``keys``."""
    with _of(store) as db:
        for table, *of in map(json.loads, keys if db is not None else ()):
            names, _others = _columns()[table]
            db.execute(f"DELETE FROM {table} WHERE {_match(names)}", of)


def _list(names: Iterable[str]) -> str:
    return ", ".join(names)


def _match(names: Iterable[str]) -> str:
    return " AND ".join(f"{name} = ?" for name in names)


__all__ = [
    "delete_drive_rows",
    "is_drive_row",
    "let_go_of",
    "read_drive_rows",
    "row_key",
    "write_drive_row",
]
