"""A small JSON file that several servers of one config folder read and change."""

import json
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any

from kohakuterrarium.mcp_server.records import write_json
from kohakuterrarium.utils.file.atomic import open_to_read
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy

_LOCK_SECONDS = 5


class SharedFile:
    """Tells when the file is another one than at the last reading. Methods block."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._stamp: tuple[int, int, int] | None = None
        self._was_read = False

    def news(self) -> dict[str, Any] | None:
        """The content if it is new, empty without a file; None when it is the same.

        Raises ``ValueError`` once for a file that makes no sense, and ``OSError``
        as long as it cannot be opened.
        """
        try:
            stat = self._path.stat()
            # Every write makes a new file; two within one tick differ in its number.
            stamp = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
        except FileNotFoundError:
            stamp = None
        if self._was_read and stamp == self._stamp:
            return None
        text = None
        if stamp is not None:
            with open_to_read(self._path, encoding="utf-8") as file:
                text = file.read()
        self._was_read, self._stamp = True, stamp
        if text is None:
            return {}
        content = json.loads(text)
        if not isinstance(content, dict):
            raise ValueError("not an object")
        return content

    @contextmanager
    def changing(self) -> Iterator[None]:
        """Keep other servers from changing the file meanwhile."""
        lock = FileLock(self._path.with_suffix(".lock"))
        deadline = time.monotonic() + _LOCK_SECONDS
        while not lock.held:
            with suppress(FileLockBusy):
                lock.acquire()
                break
            if time.monotonic() > deadline:
                raise TimeoutError(f"{self._path.name} is locked")
            time.sleep(0.02)
        with lock:
            yield

    def write(self, content: dict[str, Any]) -> None:
        write_json(self._path, {"version": 1, **content})
        self._was_read = False


__all__ = ["SharedFile"]
