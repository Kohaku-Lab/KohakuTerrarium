"""Keep a saved session as it is while another machine gets it."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.store.lifecycle.lock import (
    acquire_writer_lock,
    release_writer_lock,
)


def check_in_use(path: Path) -> None:
    """Raise :class:`SessionLockedError` when a session goes on in a newer file."""
    if path.is_file() and (current := current_file(path)) != path:
        raise SessionLockedError(
            f"Session was opened meanwhile and goes on in {current}, not in {path}"
        )


@contextmanager
def held_as_it_is(path: Path) -> Iterator[None]:
    """Let no process write to a session file or convert it.

    Raises :class:`SessionLockedError` when somebody has the session open.
    """
    if not path.is_file():
        yield
        return
    lock = acquire_writer_lock(str(path))
    try:
        check_in_use(path)
        yield
    finally:
        release_writer_lock(lock)


__all__ = ["check_in_use", "held_as_it_is"]
