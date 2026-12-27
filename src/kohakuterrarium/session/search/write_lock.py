"""One writer at a time for the history index of a session, and one maker of its vectors."""

import hashlib
import os
import threading
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.file.temp import user_temp_folder

# How long one write waits for another; a step holds the lock well under a second.
WRITE_WAIT = 5.0
_POLL_SECONDS = 0.005

# Who made no vector for so long is not waited for any more.
_TURN_SECONDS = 60.0
# How often a turn that another one has is asked for.
TURN_POLL_SECONDS = 0.05


class IndexBusyError(TimeoutError):
    """Another writer kept the history index of a session to itself."""


def _lock_file(path: str, ending: str = "") -> Path:
    """The lock file of a session, the same for every process of one user."""
    name = os.path.normcase(os.path.realpath(path))
    digest = hashlib.sha256(name.encode("utf-8", "surrogatepass")).hexdigest()[:32]
    return user_temp_folder("index") / f"{digest}{ending}.lock"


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


class EmbeddingTurn:
    """Held while a model makes vectors for an index, by every handle in every process.

    A service is paid for each text, so whoever waited reads anew what is missing.
    """

    def __init__(self, path: str) -> None:
        self._file = FileLock(_lock_file(path, "-vectors"), keep_open=True)
        # Since when another one has it, and how many vectors there were then.
        self._waited: tuple[float, int] | None = None

    def take(self, made: int) -> bool:
        """Take it if it is free; ``made`` is how many vectors the index has now.

        True as well once who has it made none for a long time.
        """
        try:
            self._file.acquire()
        except FileLockBusy:
            now = time.monotonic()
            if self._waited is None or self._waited[1] != made:
                self._waited = now, made
            return now - self._waited[0] > _TURN_SECONDS
        return True

    def give_back(self) -> None:
        """End the turn, also one that was only waited for."""
        self._waited = None
        if self._file.held:
            self._file.release()

    def close(self) -> None:
        """Close the lock file; it must not be used afterwards."""
        self._file.close()
