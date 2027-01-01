"""A small JSON file that several servers of one config folder read and change."""

import json
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import fields
from pathlib import Path
from typing import Any, Generic, TypeVar

from kohakuterrarium.hosting.records import write_json
from kohakuterrarium.utils.file.atomic import keep_damaged, read_all
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

T = TypeVar("T")

_LOCK_SECONDS = 5
# What reading a list raises that was damaged or written by another program.
_SENSELESS = (ValueError, KeyError, TypeError, AttributeError)


class SharedFile:
    """Tells when the file is another one than at the last reading. Methods block."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._stamp: tuple[int, int, int] | None = None
        self._was_read = False

    def news(self) -> dict[str, Any] | None:
        """The content if it is new, empty without a file; None when it is the same.

        Raises ``ValueError`` once for a file that makes no sense, and ``OSError``
        as long as it cannot be read, also while the disk it was on is away.
        """
        try:
            stat = self._path.stat()
            # Every write makes a new file; two within one tick differ in its number.
            stamp = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
        except FileNotFoundError:
            if self._stamp is not None and not self._path.parent.parent.exists():
                raise
            stamp = None
        if self._was_read and stamp == self._stamp:
            return None
        text = None
        if stamp is not None:
            text = read_all(self._path, encoding="utf-8")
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

    def read_again(self) -> None:
        """Have the next :meth:`news` read the file whether it changed or not."""
        self._was_read = False

    def write(self, content: dict[str, Any]) -> None:
        write_json(self._path, {"version": 1, **content})
        self.read_again()


class SharedList(Generic[T]):
    """What such a file says, as ``parse`` makes it: one value for all threads.

    While the file cannot be read or makes no sense, the value is the last one it gave, so
    that nobody is forgotten for it. Whoever changes the value copies it. Methods block.
    """

    def __init__(self, path: Path, parse: Callable[[dict[str, Any]], T]) -> None:
        self._path = path
        self._file = SharedFile(path)
        self._parse = parse
        self._value = parse({})
        self._is_known = False
        # A reader has the stamp of a file and its value together, or neither.
        self._reading = threading.RLock()

    def value(self) -> T:
        """What the file says now. Raises ``OSError`` when it could never be read."""
        with self._reading:
            try:
                self._take_news()
            except OSError as exc:
                if not self._is_known:
                    raise
                logger.debug("A list is not read", path=str(self._path), error=str(exc))
            return self._value

    @contextmanager
    def changing(self) -> Iterator[T]:
        """Keep everybody else from changing the file, and give what it says now.

        Raises ``OSError`` when it cannot be read: then it must not be written.
        """
        with self._file.changing():
            with self._reading:
                self._file.read_again()
                self._take_news()
                value = self._value
            yield value

    def write(self, content: dict[str, Any]) -> None:
        """Replace the file, inside of :meth:`changing`."""
        self._file.write(content)
        with self._reading:
            self._file.read_again()
            with suppress(OSError):
                self._take_news()

    def _take_news(self) -> None:
        try:
            content = self._file.news()
            if content is not None:
                self._value = self._parse(content)
        except _SENSELESS as exc:
            logger.warning("A list is damaged", path=str(self._path), error=str(exc))
            keep_damaged(self._path, read_all(self._path))
        self._is_known = True


def known_part(cls: type, row: dict[str, Any]) -> dict[str, Any]:
    """What the dataclass ``cls`` has of a ``row``, which a later KT may have written."""
    names = {one.name for one in fields(cls)}
    return {name: value for name, value in row.items() if name in names}


__all__ = ["SharedFile", "SharedList", "known_part"]
