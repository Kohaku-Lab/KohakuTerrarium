"""Keep a saved session as it is while another machine gets it."""

import asyncio
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.store.lifecycle.alone import kept_for_copy
from kohakuterrarium.session.store.lifecycle.open import finish_owned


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


@asynccontextmanager
async def held_off_loop(path: Path) -> AsyncIterator[None]:
    """:func:`held_as_it_is` for the event loop: the wait for a session that has just
    ended, and whose file is being closed, is on another thread."""
    holding = held_as_it_is(path)
    try:
        await finish_owned(asyncio.to_thread(holding.__enter__))
    except asyncio.CancelledError:
        await finish_owned(asyncio.to_thread(holding.__exit__, None, None, None))
        raise
    try:
        yield
    finally:
        await finish_owned(asyncio.to_thread(holding.__exit__, None, None, None))


__all__ = ["check_in_use", "held_as_it_is", "held_off_loop"]
