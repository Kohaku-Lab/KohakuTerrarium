"""One writer at a time for the history index of a session file."""

import getpass
import hashlib
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy

# How long one write waits for another; a step holds the lock well under a second.
WRITE_WAIT = 5.0
_POLL_SECONDS = 0.005


class IndexBusyError(TimeoutError):
    """Another writer kept the history index of a session to itself."""


def _lock_file(path: str) -> Path:
    """The lock file of a session, the same for every process of one user."""
    name = os.path.normcase(os.path.realpath(path))
    digest = hashlib.sha256(name.encode("utf-8", "surrogatepass")).hexdigest()[:32]
    try:
        user = getpass.getuser()
    except (KeyError, OSError, ImportError):
        user = "user"
    folder = f"kohakuterrarium-index-{hashlib.sha256(user.encode()).hexdigest()[:8]}"
    return Path(tempfile.gettempdir()) / folder / f"{digest}.lock"


class IndexWriteLock:
    """Held around each short index write, by every handle in every process.

    A writer reads the committed index again after it entered. Reentrant
    within one thread.
    """

    def __init__(self, path: str) -> None:
        self._file = FileLock(_lock_file(path), keep_open=True)
        self._owner = threading.RLock()
        self._depth = 0

    def __enter__(self) -> "IndexWriteLock":
        self._owner.acquire()
        try:
            if not self._depth:
                self._take()
            self._depth += 1
        except BaseException:
            self._owner.release()
            raise
        return self

    def _take(self) -> None:
        deadline = time.monotonic() + WRITE_WAIT
        while True:
            try:
                return self._file.acquire()
            except FileLockBusy as exc:
                if time.monotonic() >= deadline:
                    raise IndexBusyError(
                        "The history index of this session is being written "
                        f"elsewhere (pid {exc.holder_pid})"
                    ) from exc
            time.sleep(_POLL_SECONDS)

    def close(self) -> None:
        """Close the lock file; the lock must not be used afterwards."""
        with self._owner:
            self._file.close()

    def __exit__(self, *exc: Any) -> None:
        self._depth -= 1
        try:
            if not self._depth:
                self._file.release()
        finally:
            self._owner.release()
