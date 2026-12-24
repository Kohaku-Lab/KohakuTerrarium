"""One resume of a saved session at a time, whoever asks for it.

The page, a program, an agent that manages KT and the return after a restart all take
their turn here. Who comes second then finds the session of the first running.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from weakref import WeakValueDictionary

from kohakuterrarium.session.files import session_key


@dataclass
class _Turn:
    """The session files that one resume holds."""

    keys: frozenset[str]
    over: bool = False


# Session file -> the lock of its resumes, for as long as one holds it or waits.
_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()
# The turns that the running code is a part of.
_mine: ContextVar[tuple[_Turn, ...]] = ContextVar("resume_turns", default=())


@asynccontextmanager
async def one_resume(*paths: str | Path) -> AsyncIterator[bool]:
    """Hold the sessions of ``paths`` against every other resume of them.

    Gives whether another one had to end first: what was read of the sessions before
    may not hold any more. A step inside of a turn may ask for the same files again.
    """
    held = {key for turn in _mine.get() if not turn.over for key in turn.keys}
    keys = sorted({session_key(path) for path in paths} - held)
    locks = [_locks.setdefault(key, asyncio.Lock()) for key in keys]
    waited = any(lock.locked() for lock in locks)
    taken: list[asyncio.Lock] = []
    try:
        # Always in the same order, so that two teams never wait for each other.
        for lock in locks:
            await lock.acquire()
            taken.append(lock)
        turn = _Turn(frozenset(keys))
        before = _mine.set((*_mine.get(), turn))
        try:
            yield waited
        finally:
            turn.over = True
            _mine.reset(before)
    finally:
        for lock in taken:
            lock.release()


__all__ = ["one_resume"]
