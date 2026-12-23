"""Tell a whole session file from one that is cut off or no database (blocking)."""

import sqlite3
from contextlib import closing
from pathlib import Path

from kohakuterrarium.session.files import version_in_name
from kohakuterrarium.session.vault.read import wal_path

_MAGIC = b"SQLite format 3\0"
_HEADER = 100


def is_database(path: Path) -> bool:
    """Whether a file begins like a SQLite database, so that rows may be readable."""
    try:
        with path.open("rb") as file:
            return file.read(len(_MAGIC)) == _MAGIC
    except OSError:
        return False


def looks_broken(path: Path) -> bool:
    """Whether the start and the length of a file show that it is not whole.

    Reads the header only. A file with write-ahead data is not judged, nor is
    an empty one that a new session may be about to fill.
    """
    try:
        size = path.stat().st_size
        wal = wal_path(path)
        if wal.exists() and wal.stat().st_size:
            return False
        if not size:
            return version_in_name(path) > 0
        with path.open("rb") as file:
            head = file.read(_HEADER)
    except OSError:
        return False
    if len(head) < _HEADER or not head.startswith(_MAGIC):
        return True
    page_size = int.from_bytes(head[16:18], "big")
    pages = int.from_bytes(head[28:32], "big")
    # The count holds only when it was written with the last change.
    counted = head[24:28] == head[92:96]
    return counted and size < pages * (0x10000 if page_size == 1 else page_size)


def is_sound(path: Path) -> bool:
    """Whether SQLite finds the whole file in order. Reads all of it."""
    try:
        uri = f"{path.resolve().as_uri()}?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            return db.execute("PRAGMA quick_check(1)").fetchone() == ("ok",)
    except sqlite3.DatabaseError:
        return False
