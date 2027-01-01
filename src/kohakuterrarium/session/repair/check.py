"""Tell a whole session file from a damaged one (blocking)."""

import re
import sqlite3
from pathlib import Path

from kohakuterrarium.session.files import version_in_name
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.repair.mark import FileMark, file_mark
from kohakuterrarium.session.store.lifecycle.tables import TABLES_SQL
from kohakuterrarium.session.vault.apart.process import run_apart
from kohakuterrarium.session.vault.apart.program import (
    CORRUPT,
    OTHERS,
    is_corruption,
)
from kohakuterrarium.session.vault.read import wal_path
from kohakuterrarium.utils.file.beside import read_start
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_MAGIC = b"SQLite format 3\0"
_HEADER = 100
_CODE_IN_REPORT = re.compile(r"error code=(\d+)")
# Files as they were when SQLite looked at them, and what it said.
_looked: dict[str, tuple[FileMark, str]] = {}


def is_database(path: Path) -> bool:
    """Whether a file begins like a SQLite database, so that rows may be readable."""
    try:
        return read_start(path, len(_MAGIC)) == _MAGIC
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
        head = read_start(path, _HEADER)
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
    """Whether SQLite finds the whole file in order, and its tables are those of KT.

    Reads all of it, once for a file as it is now. A file that cannot be read for
    another reason than damage raises that error.
    """
    report = _report_of(path)
    if report in ("ok", OTHERS):
        return report == "ok"
    code = _CODE_IN_REPORT.search(report)
    if code and int(code[1]) & 0xFF not in CORRUPT:
        raise sqlite3.OperationalError(report)
    return False


def has_tables_of_others(path: Path) -> bool:
    """Whether a file that SQLite finds in order has other tables than KT makes."""
    return not looks_broken(path) and _report_of(path) == OTHERS


def is_whole_by(path: Path, script: str) -> bool:
    """Whether the tables of the database at ``path`` are as ``script`` makes them. Of one that
    is damaged, or cannot be read now, its own readers tell."""
    try:
        return _report_of(path, script) != OTHERS
    except sqlite3.Error as error:
        logger.info("Database not looked at", path=str(path), error=str(error))
        return True


def _report_of(path: Path, script: str = TABLES_SQL) -> str:
    """What SQLite says of the whole file."""
    key, mark = str(path), file_mark(path)
    if mark is not None and key in _looked and _looked[key][0] == mark:
        return _looked[key][1]
    try:
        report = run_apart("check", path, live_store_for(path) is None, script)
    except sqlite3.Error as error:
        if is_corruption(error):
            return str(error)
        raise
    if mark is not None and report in ("ok", OTHERS):
        _looked[key] = mark, report
    return report


def is_damaged(path: Path) -> bool:
    """Whether a session file has to be mended.

    SQLite takes an empty file for a new database and a last page that is cut for a
    whole one, so the length of the file is looked at first.
    """
    return looks_broken(path) or not is_sound(path)
