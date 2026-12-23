"""Read the rows that are left in a damaged session file (blocking)."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

from kohakuterrarium.session.repair.check import is_corruption
from kohakuterrarium.session.store.lifecycle.tables import TABLE_NAMES
from kohakuterrarium.session.vault.pages import PAGE_SIZE

_BATCH = 256
# How many rows past the last one seen may still be there when the end is damaged.
_BEYOND = 4096
_Row = tuple[bytes, bytes]
# What reading a row of random bytes can end in, besides SQLite's word for damage.
_LOST_ROW = ("too big", "Could not decode")
# SQLITE_IOERR_SHORT_READ: the page would lie past the end of the file.
_PAST_THE_END = 522


def _check_lost(error: sqlite3.DatabaseError) -> None:
    """Raise ``error`` again unless what was read is damaged."""
    lost = getattr(error, "sqlite_errorcode", None) == _PAST_THE_END
    lost = lost or any(words in str(error) for words in _LOST_ROW)
    if not lost and not is_corruption(error):
        raise error


def salvage(source: Path, target: Path) -> int:
    """Copy every readable row of ``source`` into the new file ``target``.

    Returns how many there were. ``source`` is only read. An error that is no damage,
    such as a file locked just now, ends it: rows that are there must not be missed.
    """
    count = 0
    uri = f"{source.resolve().as_uri()}?mode=ro"
    with (
        closing(sqlite3.connect(uri, uri=True)) as old,
        closing(sqlite3.connect(target)) as new,
    ):
        new.execute(f"PRAGMA page_size = {PAGE_SIZE}")
        try:
            # Lets SQLite read a file that is shorter than it says.
            old.execute("PRAGMA writable_schema = ON")
            names = {n for (n,) in old.execute("SELECT name FROM sqlite_master")}
        except sqlite3.DatabaseError as error:
            _check_lost(error)
            names = set()
        for table in TABLE_NAMES:
            new.execute(
                f"CREATE TABLE {table} "
                "(key BLOB PRIMARY KEY NOT NULL, value BLOB NOT NULL)"
            )
            if table not in names:
                continue
            for rows in _rows(old, table):
                new.executemany(f"INSERT OR IGNORE INTO {table} VALUES (?, ?)", rows)
                count += len(rows)
        new.commit()
    return count


def _rows(db: sqlite3.Connection, table: str) -> Iterator[list[_Row]]:
    read = f"SELECT key, value FROM {table} NOT INDEXED WHERE rowid BETWEEN ? AND ?"
    for start in range(1, _last_row(db, table) + 1, _BATCH):
        end = start + _BATCH - 1
        try:
            found = db.execute(read, (start, end)).fetchall()
        except sqlite3.DatabaseError as error:
            _check_lost(error)
            found = []
            for row in range(start, end + 1):
                try:
                    found += db.execute(read, (row, row)).fetchall()
                except sqlite3.DatabaseError as error:
                    _check_lost(error)
        if found:
            yield found


def _last_row(db: sqlite3.Connection, table: str) -> int:
    """The highest row number of ``table``, or one above it when that is damaged."""
    try:
        query = f"SELECT rowid FROM {table} NOT INDEXED ORDER BY rowid DESC LIMIT 1"
        return next(iter(db.execute(query)), (0,))[0]
    except sqlite3.DatabaseError as error:
        _check_lost(error)
    last = 0
    index = f"INDEXED BY sqlite_autoindex_{table}_1"
    for way in ("NOT INDEXED ORDER BY rowid", index, f"{index} ORDER BY key DESC"):
        try:
            for (row,) in db.execute(f"SELECT rowid FROM {table} {way}"):
                last = max(last, row)
        except sqlite3.DatabaseError as error:
            _check_lost(error)
    return last + _BEYOND
