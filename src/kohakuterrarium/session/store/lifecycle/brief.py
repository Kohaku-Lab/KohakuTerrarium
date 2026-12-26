"""A saved session that is written to for a moment."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from kohakuterrarium.session.store import SessionStore


@contextmanager
def opened_briefly(path: str | Path) -> Iterator[SessionStore]:
    """The session at ``path``, whose only writer this is until the block ends.

    Raises :class:`SessionLockedError` when somebody has the session open. Whoever opens
    it during the block waits for its end, so nothing in it may wait for them, and nothing
    may be awaited (requires blocking).
    """
    store = SessionStore(path, writer_lock=True, brief=True)
    try:
        yield store
    finally:
        store.close(update_status=False)


__all__ = ["opened_briefly"]
