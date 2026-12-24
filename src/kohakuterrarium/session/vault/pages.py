"""The page size of KT's KohakuVault files."""

import sqlite3
from pathlib import Path

from kohakuterrarium.session.vault.apart.process import run_apart
from kohakuterrarium.utils.file.beside import read_start
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Bytes of a page in a new file. A commit writes every page it touches whole.
PAGE_SIZE = 4096
# The same in a session file, where nearly every commit adds a few hundred bytes.
SESSION_PAGE_SIZE = 1024
# Where the header of an SQLite file tells its page size; 1 stands for 65536.
_SIZE_AT = slice(16, 18)


def page_size(path: Path) -> int:
    """Bytes of a page of the file, or 0 when it holds no database yet."""
    try:
        size = int.from_bytes(read_start(path, 18)[_SIZE_AT], "big")
    except FileNotFoundError:
        return 0
    return 65536 if size == 1 else size


def shrink_pages(path: Path) -> None:
    """Give a small file with larger pages the present size, unless it is in use."""
    if page_size(path) <= PAGE_SIZE:
        return
    try:
        run_apart("shrink", path, PAGE_SIZE)
    except sqlite3.Error as exc:
        logger.info("File keeps its page size", path=str(path), error=str(exc))
