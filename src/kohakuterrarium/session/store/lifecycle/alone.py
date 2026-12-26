"""Writes into the host's copy of a session, of which others may open the file."""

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


@contextmanager
def alone_in(path: str | Path) -> Iterator[None]:
    """Be the only writer of the session at ``path`` for a moment (requires blocking).

    Raises :class:`SessionLockedError` when somebody has it open to write. Whoever opens
    it meanwhile waits.
    """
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
    return lock.is_taken() and not lock.is_held_briefly()


__all__ = ["alone_in", "is_open_to_write", "write_alone"]
