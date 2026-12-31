"""One look at the disk for a whole answer.

A list asks for the same few files and folders once per row. Inside a
:func:`one_look` block each of them is looked at once, so the answer shows the
disk at one moment. Outside a block every call looks again, so a change by
another process is seen by the next answer. A block only reads: what is written
inside it is not seen there.
"""

import asyncio
import functools
import os
import threading
from collections.abc import Callable, Hashable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from pathlib import Path
from typing import Any, Generic, ParamSpec, TypeVar

from kohakuterrarium.utils.file.path import real_path

_P = ParamSpec("_P")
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


class HandedOver(Generic[_P, _T]):
    """A function that a thread of a :func:`one_look` block may ask before its caller.

    :meth:`ahead` keeps the answer for the next call with the same arguments, which
    takes it for its own. Every other call finds its answer itself.
    """

    def __init__(self, find: Callable[_P, _T]) -> None:
        functools.update_wrapper(self, find)
        self._find = find

    def __call__(self, *args: _P.args, **kwargs: _P.kwargs) -> _T:
        look = _current.get()
        if look is not None and look.found:
            key = self._key(args, kwargs)
            if key in look.found:
                return look.found.pop(key)
        return self._find(*args, **kwargs)

    def ahead(self, *args: _P.args, **kwargs: _P.kwargs) -> _T:
        """Find the answer now; it still belongs to the call that takes it (blocking)."""
        found = self._find(*args, **kwargs)
        look = _current.get()
        if look is not None and look.users:
            look.found[self._key(args, kwargs)] = found
        return found

    def _key(self, args: tuple, kwargs: dict[str, Any]) -> Hashable:
        return "handed over", id(self), repr(args), repr(sorted(kwargs.items()))


class Kept:
    """Answers about the disk for which no event loop waits a second time.

    On a loop the answer is what was found last, and a thread looks again for whoever
    asks next. Without a loop, and at the first time, it is looked up.
    """

    def __init__(self) -> None:
        self._known: dict[Hashable, Any] = {}
        self._looking: set[Hashable] = set()

    def get(self, key: Hashable, find: Callable[[], _T]) -> _T:
        """``find()``, or what it gave last (blocking, except as said above)."""
        known = self._known
        try:
            loop = asyncio.get_running_loop()
            last = known[key]
        except (RuntimeError, KeyError):
            return self._look(known, key, find)
        if key not in self._looking:
            self._looking.add(key)
            look = functools.partial(self._look_again, known, key, find)
            loop.run_in_executor(None, copy_context().run, look)
        return last

    def forget(self) -> None:
        """Have the next one who asks look it up; a look that is under way does not count."""
        self._known = {}

    def _look(self, known: dict[Hashable, Any], key: Hashable, find: Callable) -> Any:
        known[key] = found = find()
        return found

    def _look_again(
        self, known: dict[Hashable, Any], key: Hashable, find: Callable
    ) -> None:
        try:
            self._look(known, key, find)
        except Exception:
            # Whoever asks next looks for itself, and hears of the fault.
            known.pop(key, None)
        finally:
            self._looking.discard(key)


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


def resolved(path: str | Path) -> Path:
    """``path`` in full and without links."""
    return once(("resolved", str(path)), lambda: Path(path).resolve())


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


__all__ = [
    "HandedOver",
    "Kept",
    "Look",
    "file_key",
    "is_dir",
    "once",
    "one_look",
    "resolved",
    "stat_of",
    "state_of",
]
