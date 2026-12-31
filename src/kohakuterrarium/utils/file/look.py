"""One look at the disk for a whole answer.

A list asks for the same few files and folders once per row. Inside a
:func:`one_look` block each of them is looked at once, so the answer shows the
disk at one moment. Outside a block every call looks again, so a change by
another process is seen by the next answer. A block only reads: what is written
inside it is not seen there.
"""

import os
import threading
from collections.abc import Callable, Hashable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any, TypeVar

from kohakuterrarium.utils.file.path import real_path

_T = TypeVar("_T")
_lock = threading.Lock()


class Look:
    """What was seen so far. It ends, and forgets, when the last block using it does."""

    def __init__(self) -> None:
        self.found: dict[Hashable, Any] = {}
        self.users = 0


_current: ContextVar[Look | None] = ContextVar("one_look", default=None)


@contextmanager
def one_look(shared: Look | None = None) -> Iterator[None]:
    """Answer repeated questions in the block once; an inner block joins the outer one.

    Blocks given the same ``shared`` look see the same, as tasks that run side
    by side. A task started in a block and still running after it looks afresh.
    """
    look = shared or _current.get()
    if look is None or (shared is None and not look.users):
        look = Look()
    with _lock:
        look.users += 1
    token = _current.set(look)
    try:
        yield
    finally:
        _current.reset(token)
        with _lock:
            look.users -= 1
            if not look.users:
                look.found = {}


def once(key: Hashable, find: Callable[[], _T]) -> _T:
    """``find()``, or what it gave for ``key`` earlier in the block (blocking)."""
    look = _current.get()
    if look is None or not look.users:
        return find()
    found = look.found
    if key not in found:
        found[key] = find()
    return found[key]


def stat_of(path: str | Path) -> os.stat_result | None:
    """The ``stat`` of ``path``; None when it does not exist."""
    return once(("stat", str(path)), lambda: _stat(path))


def state_of(found: os.stat_result) -> tuple[int, int, int]:
    """What differs once a file was written: also when that was within one step of the
    clock and left its size, if it was replaced as a whole."""
    return found.st_ino, found.st_mtime_ns, found.st_size


def file_tag(modified: int, size: int) -> str:
    """The mark of a file last changed at ``modified`` (nanoseconds) and ``size`` bytes
    long: another one once the file has changed."""
    return f"{modified:x}-{size:x}"


def is_dir(path: str | Path) -> bool:
    """Whether ``path`` is a folder."""
    return once(("folder", str(path)), lambda: os.path.isdir(path))


def file_key(path: str | Path) -> str:
    """One text per file: resolved, and case-folded where the filesystem ignores case."""
    return once(
        ("key", str(path)),
        lambda: os.path.normcase(str(real_path(Path(path).expanduser()))),
    )


def _stat(path: str | Path) -> os.stat_result | None:
    try:
        return os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return None


__all__ = ["Look", "file_key", "is_dir", "once", "one_look", "stat_of", "state_of"]
