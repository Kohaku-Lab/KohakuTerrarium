"""Keep a saved session as it is while another machine gets it."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.store.lifecycle.alone import kept_for_copy


def check_in_use(path: Path) -> None:
    """Raise :class:`SessionLockedError` when a session goes on in a newer file."""
    if path.is_file() and (current := current_file(path)) != path:
        raise SessionLockedError(
            f"Session was opened meanwhile and goes on in {current}, not in {path}"
        )


@contextmanager
def held_as_it_is(path: Path) -> Iterator[None]:
    """Let no process convert a session file or write to it, but for what the machine
    that gets it sends of it.

    Raises :class:`SessionLockedError` when somebody has the session open.
    """
    if not path.is_file():
        yield
        return
    with kept_for_copy(path):
        check_in_use(path)
        yield


__all__ = ["check_in_use", "held_as_it_is"]
