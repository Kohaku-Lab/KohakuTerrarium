"""Tell a whole session file from a damaged one (blocking)."""

import re
import sqlite3
from pathlib import Path

from kohakuterrarium.session.files import version_in_name
from kohakuterrarium.session.occupancy.registry import (
    close_beside,
    live_store_for,
)
from kohakuterrarium.session.repair.mark import FileMark, file_mark
from kohakuterrarium.session.vault.read import wal_path

_MAGIC = b"SQLite format 3\0"
_HEADER = 100
_READ_AT_ONCE = 1 << 20
# SQLITE_CORRUPT and SQLITE_NOTADB, and their words where Python gives no number.
_CORRUPT = frozenset({11, 26})
_CORRUPT_WORDS = ("malformed", "not a database")
_CODE_IN_REPORT = re.compile(r"error code=(\d+)")
# Files SQLite found in order, as they were then.
_sound: dict[str, FileMark | None] = {}


def is_corruption(error: BaseException) -> bool:
    """Whether SQLite says that a file is damaged, not that it cannot be read just now."""
    code = getattr(error, "sqlite_errorcode", None)
    if code is not None:
        return code & 0xFF in _CORRUPT
    return isinstance(error, sqlite3.Error) and any(
        words in str(error) for words in _CORRUPT_WORDS
    )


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
    an empty one that a new session may be about to fill, nor one that a store of
    this process has open.
    """
    if live_store_for(path) is not None:
        return False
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


def _bring_into_memory(path: Path) -> None:
    """Have the system read ``path`` in one go; SQLite asks for one small page at a time."""
    try:
        with path.open("rb", buffering=0) as file:
            while file.read(_READ_AT_ONCE):
                pass
    except OSError:
        # SQLite says what is wrong with it.
        pass


def is_sound(path: Path) -> bool:
    """Whether SQLite finds the whole file in order.

    Reads all of it, once for a file as it is now. A file that cannot be read for
    another reason than damage raises that error.
    """
    key, mark = str(path), file_mark(path)
    if mark is not None and _sound.get(key) == mark:
        return True
    if live_store_for(path) is None:
        _bring_into_memory(path)
    try:
        uri = f"{path.resolve().as_uri()}?mode=ro"
        db = sqlite3.connect(uri, uri=True, check_same_thread=False)
        try:
            [report] = db.execute("PRAGMA quick_check(1)").fetchone()
        finally:
            close_beside(path, db.close)
    except sqlite3.Error as error:
        if is_corruption(error):
            return False
        raise
    if report == "ok":
        _sound[key] = mark
        return True
    code = _CODE_IN_REPORT.search(report)
    if code and int(code[1]) & 0xFF not in _CORRUPT:
        raise sqlite3.OperationalError(report)
    return False


def is_damaged(path: Path) -> bool:
    """Whether a session file has to be mended, by the word of SQLite.

    A converted file is never empty, which SQLite takes for a new database.
    """
    return (looks_broken(path) and not path.stat().st_size) or not is_sound(path)
