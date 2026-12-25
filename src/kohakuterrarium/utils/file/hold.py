"""A lock on an open SQLite file that no other handle of this process can end.

SQLite's own locks belong to the process on Linux and macOS: closing any handle on
the file, also one that only read it, drops them all. Another program may then take
the write-ahead log away from under the open database.
"""

import os
import struct
import sys
from pathlib import Path

from kohakuterrarium.utils.file.beside import (
    begin_use,
    end_use,
    file_identity,
    forget_use,
    open_beside,
)
from kohakuterrarium.utils.logging import get_logger

try:
    import fcntl
except ImportError:
    fcntl = None

logger = get_logger(__name__)

# Linux has locks that belong to one handle; the layout below is that of its 64 bits.
_HERE = sys.platform in ("linux", "android") and sys.maxsize > 2**32
# F_OFD_SETLK by its number: a Python built on an old system has no name for it.
_SET = 37 if _HERE and fcntl is not None else None
# The bytes every reader of a SQLite file has locked, and the layout of ``flock``.
_READERS = (0x40000000 + 2, 510)
# The byte of the shared memory that says that somebody uses it.
_IN_USE = (128, 1)
_FLOCK = "hhqqi4x"
# What bytes 18 and 19 of a file with a write-ahead log are.
_WRITE_AHEAD = b"\x02\x02"


class FileHold:
    """One user of the SQLite file ``path``, from before it is opened until it is closed.

    Create it first, :meth:`take` it when the database is open, :meth:`release` it
    before the database is closed and :meth:`close` it afterwards. In between it shares
    the locks of the readers, where the system has such a lock. A file without a
    write-ahead log is not locked, for its writers must be alone. Everywhere it can
    tell whether the open file still :meth:`reaches` its drive and :meth:`is_current`.
    """

    def __init__(self, path: str | Path) -> None:
        self._identity = file_identity(path)
        self._locks: list[tuple[int, tuple[int, int]]] = []
        self._handles: list[int] = []
        begin_use(self._identity)
        self._closed = False

    def take(self) -> None:
        """Lock the open file, and its shared memory against being made anew."""
        if self._handles:
            return
        try:
            main = self._open(self._identity)
            if _SET is not None and os.pread(main, 2, 18) == _WRITE_AHEAD:
                self._lock(main, _READERS)
                self._lock(self._open(f"{self._identity}-shm"), _IN_USE)
        except OSError as exc:
            logger.debug("Database file not held", path=self._identity, error=str(exc))

    @property
    def held(self) -> bool:
        """Whether it has a lock now."""
        return bool(self._locks)

    def reaches(self) -> bool:
        """Whether a file that was open here still answers, also when it is back.

        A handle on a drive that went away stays dead, and SQLite takes such a file
        for a busy one and waits for it ten seconds. True where that is not known.
        """
        main = next(iter(self._handles), None)
        if main is None:
            return True
        try:
            os.lseek(main, 0, os.SEEK_SET)
            os.read(main, 1)
        except OSError:
            return False
        return True

    def is_current(self) -> bool:
        """Whether it answers, and no other file or folder took the place of its own.

        Windows lets nobody exchange an open file.
        """
        if not self.reaches():
            return False
        main = next(iter(self._handles), None)
        if main is None or os.name == "nt":
            return True
        try:
            return os.path.samestat(os.fstat(main), os.stat(self._identity))
        except FileNotFoundError:
            return os.path.isdir(os.path.dirname(self._identity))
        except OSError:
            return False

    def _open(self, file: str) -> int:
        handle = open_beside(file)
        self._handles.append(handle)
        return handle

    def _lock(self, handle: int, where: tuple[int, int]) -> None:
        _set(handle, fcntl.F_RDLCK, where)
        self._locks.append((handle, where))

    def release(self) -> None:
        """Give the locks back; a second call does nothing."""
        locks, self._locks = self._locks, []
        for handle, where in locks:
            _set(handle, fcntl.F_UNLCK, where)

    def close(self) -> None:
        """End this use; a second call does nothing."""
        if self._closed:
            return
        self._closed = True
        self._locks = []
        handles, self._handles = self._handles, []
        end_use(self._identity, handles)

    def __del__(self) -> None:
        if not getattr(self, "_closed", True):
            self._closed = True
            forget_use(self._identity, self._handles)


def _set(handle: int, kind: int, where: tuple[int, int]) -> None:
    order = struct.pack(_FLOCK, kind, os.SEEK_SET, *where, 0)
    fcntl.fcntl(handle, _SET, order)
