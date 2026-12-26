"""Writes into the host's copy of a session, of which others may open the file."""

import os
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, TypeVar
from weakref import WeakKeyDictionary

from kohakuterrarium.session.store.lifecycle.lock import (
    acquire_writer_lock,
    release_writer_lock,
)
from kohakuterrarium.utils.file.lock import FileLock

T = TypeVar("T")

# The files that this process keeps for their copies, each with what a write holds.
_kept: dict[str, threading.Lock] = {}


class _LockOfStore:
    """The lock on the file of one open store, whose own file stays open with it."""

    def __init__(self, store: Any) -> None:
        self.file = FileLock(f"{store.path}.lock", keep_open=True, brief=True)
        # Held while the lock is, so that a store that closes waits for the write.
        self.guard = threading.Lock()
        store.register_companion_closer(self._close)

    def _close(self) -> None:
        with self.guard:
            self.file.close()


_locks: "WeakKeyDictionary[Any, _LockOfStore]" = WeakKeyDictionary()


def _key(path: str | Path) -> str:
    return os.path.normcase(os.path.abspath(path))


@contextmanager
def kept_for_copy(path: str | Path) -> Iterator[None]:
    """Let nobody but the host's copy write to the session at ``path`` (requires blocking).

    So a session stays as it is while a machine gets it, and what that machine sends is
    taken. Raises :class:`SessionLockedError` when somebody has it open to write.
    """
    lock = acquire_writer_lock(str(path))
    writing = _kept[_key(path)] = threading.Lock()
    try:
        yield
    finally:
        with writing:
            del _kept[_key(path)]
        release_writer_lock(lock)


@contextmanager
def alone_in(path: str | Path, known: FileLock | None = None) -> Iterator[None]:
    """Be the only writer of the session at ``path`` for a moment (requires blocking).

    Raises :class:`SessionLockedError` when somebody has it open to write. Whoever opens
    it meanwhile waits. ``known`` is the lock of a store that writes often.
    """
    if (writing := _kept.get(_key(path))) is not None:
        with writing:
            if _kept.get(_key(path)) is writing:
                yield
                return
    lock = acquire_writer_lock(str(path), brief=True, known=known)
    try:
        yield
    finally:
        release_writer_lock(lock)


def write_alone(store: Any, work: Callable[..., T], *args: Any) -> T:
    """Run ``work`` as the only writer of the file of ``store``, up to its commit.

    For the thread of the store.
    """
    if (lock := _locks.get(store)) is None:
        lock = _locks[store] = _LockOfStore(store)
    with lock.guard, alone_in(store.path, lock.file):
        found = work(*args)
        store.flush_or_hold()
        return found


def is_open_to_write(path: str | Path) -> bool:
    """Whether somebody has the session at ``path`` open for longer than a moment."""
    lock = FileLock(f"{path}.lock")
    return _key(path) not in _kept and lock.is_taken() and not lock.is_held_briefly()


__all__ = ["alone_in", "is_open_to_write", "kept_for_copy", "write_alone"]
