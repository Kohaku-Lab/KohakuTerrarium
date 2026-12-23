"""The page size of KT's KohakuVault files."""

import sqlite3
from contextlib import closing
from pathlib import Path

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Bytes of a page in a new file. A commit writes every page it touches whole.
PAGE_SIZE = 4096
# Where the header of an SQLite file tells its page size; 1 stands for 65536.
_SIZE_AT = slice(16, 18)


def page_size(path: Path) -> int:
    """Bytes of a page of the file, or 0 when it holds no database yet."""
    try:
        with open(path, "rb") as file:
            size = int.from_bytes(file.read(18)[_SIZE_AT], "big")
    except FileNotFoundError:
        return 0
    return 65536 if size == 1 else size


def shrink_pages(path: Path) -> None:
    """Give a small file with larger pages the present size, unless it is in use."""
    if page_size(path) <= PAGE_SIZE:
        return
    try:
        with closing(sqlite3.connect(path, timeout=0, isolation_level=None)) as db:
            # A write-ahead log fixes the page size; leaving it needs the file alone.
            mode = db.execute("PRAGMA journal_mode = DELETE").fetchone()[0]
            if mode == "delete":
                db.execute(f"PRAGMA page_size = {PAGE_SIZE}")
                db.execute("VACUUM")
    except sqlite3.Error as exc:
        logger.info("File keeps its page size", path=str(path), error=str(exc))
