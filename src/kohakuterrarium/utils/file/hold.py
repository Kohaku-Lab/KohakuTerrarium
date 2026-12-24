"""A lock on an open SQLite file that no other handle of this process can end.

SQLite's own locks belong to the process on Linux and macOS: closing any handle on
the file, also one that only read it, drops them all. Another program may then take
the write-ahead log away from under the open database.
"""

import os
import struct
import sys
from pathlib import Path

from kohakuterrarium.utils.logging import get_logger

try:
    import fcntl
except ImportError:
    fcntl = None

logger = get_logger(__name__)

# Linux has locks that belong to one handle; the layout below is that of its 64 bits.
_HERE = sys.platform in ("linux", "android") and sys.maxsize > 2**32
_SET = getattr(fcntl, "F_OFD_SETLK", None) if _HERE else None
# The bytes every reader of a SQLite file has locked, and the layout of ``flock``.
_SHARED_FIRST, _SHARED_SIZE = 0x40000000 + 2, 510
_FLOCK = "hhqqi4x"
# What bytes 18 and 19 of a file with a write-ahead log are.
_WRITE_AHEAD = b"\x02\x02"


class FileHold:
    """Shares the lock of the readers of ``path`` until :meth:`release`.

    Take it when the database is open, release it before the database is closed and
    :meth:`close` it afterwards. It holds nothing where the system has no such lock,
    and for a file without a write-ahead log, whose writers must be alone.
    """

    def __init__(self, path: str | Path) -> None:
        self._handle: int | None = None
        self.held = False
        if _SET is None:
            return
        try:
            self._handle = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
            if os.pread(self._handle, 2, 18) == _WRITE_AHEAD:
                _lock(self._handle, fcntl.F_RDLCK)
                self.held = True
        except OSError as exc:
            logger.debug("Database file not held", path=str(path), error=str(exc))

    def release(self) -> None:
        """Give the lock back; a second call does nothing."""
        if self.held:
            self.held = False
            _lock(self._handle, fcntl.F_UNLCK)

    def close(self) -> None:
        """Close the handle, which drops the locks of every other one on the file."""
        handle, self._handle = self._handle, None
        self.held = False
        if handle is not None:
            os.close(handle)

    def __del__(self) -> None:
        self.close()


def _lock(handle: int, kind: int) -> None:
    where = (kind, os.SEEK_SET, _SHARED_FIRST, _SHARED_SIZE, 0)
    fcntl.fcntl(handle, _SET, struct.pack(_FLOCK, *where))
