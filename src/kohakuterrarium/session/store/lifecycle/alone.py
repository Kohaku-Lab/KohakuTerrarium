"""Writes into the host's copy of a session, of which others may open the file."""

import os
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, TypeVar

from kohakuterrarium.session.store.lifecycle.lock import (
    acquire_writer_lock,
    release_writer_lock,
)
from kohakuterrarium.utils.file.lock import FileLock

T = TypeVar("T")

# The files that this process keeps for their copies, each with what a write holds.
_kept: dict[str, threading.Lock] = {}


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
def alone_in(path: str | Path) -> Iterator[None]:
    """Be the only writer of the session at ``path`` for a moment (requires blocking).

    Raises :class:`SessionLockedError` when somebody has it open to write. Whoever opens
    it meanwhile waits.
    """
    if (writing := _kept.get(_key(path))) is not None:
        with writing:
            if _kept.get(_key(path)) is writing:
                yield
                return
    lock = acquire_writer_lock(str(path), brief=True)
    try:
        yield
    finally:
        release_writer_lock(lock)


def write_alone(store: Any, work: Callable[..., T], *args: Any) -> T:
    """Run ``work`` as the only writer of the file of ``store``, up to its commit."""
    with alone_in(store.path):
        found = work(*args)
        store.flush_or_hold()
        return found


def is_open_to_write(path: str | Path) -> bool:
    """Whether somebody has the session at ``path`` open for longer than a moment."""
    lock = FileLock(f"{path}.lock")
    return _key(path) not in _kept and lock.is_taken() and not lock.is_held_briefly()


__all__ = ["alone_in", "is_open_to_write", "kept_for_copy", "write_alone"]
