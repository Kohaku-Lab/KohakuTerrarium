"""Whether a disk has room left, and how a database is read without any.

A database with a write-ahead log is read through a small file of shared memory beside it,
which a full disk does not take. A file that nobody has open can be read without it.
"""

import errno
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import Any

# More than SQLite needs to open a database, and to write a little.
_ENOUGH = 1 << 17
# With less than this nothing worth the name can be saved.
_LITTLE = 1 << 20
# With less than this a long session or a few pictures fill it.
_SHORT = 1 << 30
_NO_ROOM = {errno.ENOSPC, errno.EDQUOT}
_NO_ROOM_WINDOWS = {39, 112}
# Bytes of the shared memory that every open database has at least.
_SHARED_MEMORY = 1 << 15
# The folders that took nothing at the last try. A quota is seen by that alone.
_refused: set[str] = set()


def tells_full(error: BaseException) -> bool:
    """Whether the system refused a file because its disk is full."""
    return isinstance(error, OSError) and (
        error.errno in _NO_ROOM or getattr(error, "winerror", None) in _NO_ROOM_WINDOWS
    )


def has_no_room(folder: str | Path) -> bool:
    """Whether hardly anything can be saved in ``folder``; it writes only to one that was full."""
    if str(folder) in _refused:
        return is_full(folder)
    try:
        return shutil.disk_usage(folder).free < _LITTLE
    except OSError:
        return False


def runs_short(folder: str | Path) -> bool:
    """Whether the disk of ``folder`` is so full that who deletes there wants the room."""
    try:
        return shutil.disk_usage(folder).free < _SHORT or has_no_room(folder)
    except OSError:
        return has_no_room(folder)


def is_full(folder: str | Path) -> bool:
    """Whether the disk of ``folder`` takes nothing more, found out by a small write."""
    try:
        with tempfile.TemporaryFile(dir=folder, prefix=".kt-room-") as probe:
            probe.write(bytes(_ENOUGH))
            probe.flush()
            os.fsync(probe.fileno())
    except OSError as exc:
        if tells_full(exc):
            _refused.add(str(folder))
            return True
    _refused.discard(str(folder))
    return False


def is_open_now(path: str | Path) -> bool:
    """Whether somebody has the database open, or ended without folding its log in.

    An open that a full disk refused leaves an empty log and too little shared memory.
    """
    try:
        log = os.stat(f"{path}-wal").st_size
    except FileNotFoundError:
        return False
    return log > 0 or _size(f"{path}-shm") >= _SHARED_MEMORY


def _size(path: str) -> int:
    try:
        return os.stat(path).st_size
    except FileNotFoundError:
        return 0


def still_uri(path: str | Path) -> str:
    """Names a database for SQLite as one that nobody writes to."""
    return f"{Path(path).absolute().as_uri()}?immutable=1"


class StillConnection(sqlite3.Connection):
    """A database that is only read since its disk is full; a write says so."""

    # The file whose rows these are, where that is not the one that is open.
    stands_for = ""

    def execute(self, *args: Any) -> sqlite3.Cursor:
        try:
            return super().execute(*args)
        except sqlite3.OperationalError as exc:
            if "readonly database" not in str(exc):
                raise
            raise sqlite3.OperationalError("database or disk is full") from exc


def connect_still(path: str | Path, **options: Any) -> StillConnection:
    """Open the database at ``path`` for reading on a full disk; raises where that fails."""
    if is_open_now(path):
        _fold_log_in(path)
    db = sqlite3.connect(still_uri(path), uri=True, factory=StillConnection, **options)
    try:
        db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchall()
    except sqlite3.Error:
        db.close()
        raise
    return db


def _fold_log_in(path: str | Path) -> None:
    """Bring what the log has into the file; the last connection does that as it closes.

    Somebody who is alone needs no shared memory for it.
    """
    db = sqlite3.connect(path, timeout=1)
    try:
        db.execute("PRAGMA locking_mode = EXCLUSIVE")
        db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchall()
    finally:
        db.close()


__all__ = [
    "StillConnection",
    "connect_still",
    "has_no_room",
    "is_full",
    "is_open_now",
    "runs_short",
    "still_uri",
    "tells_full",
]
