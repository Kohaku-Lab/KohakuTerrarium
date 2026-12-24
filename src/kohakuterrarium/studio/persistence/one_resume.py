"""One resume of a saved session at a time, whoever asks for it.

The page, a program, an agent that manages KT and the return after a restart all take
their turn here. Who comes second hears how far the first is and then finds the
session running.
"""

import asyncio
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import AsyncExitStack, asynccontextmanager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from weakref import WeakValueDictionary

from kohakuterrarium.session.files import session_key
from kohakuterrarium.utils.progress import progress_sink, reporter


class FileResumes:
    """The resumes of one session file: one at a time, heard by all who wait for it."""

    def __init__(self) -> None:
        self._turn = asyncio.Lock()
        self._listeners: list[Callable[..., None]] = []
        self._last: dict[str, Any] | None = None

    @property
    def busy(self) -> bool:
        return self._turn.locked()

    def report(self, phase: str, done: int | None, total: int | None) -> None:
        """Tell all who wait where the running resume is."""
        self._last = {"phase": phase, "done": done, "total": total}
        for tell in tuple(self._listeners):
            tell(**self._last)

    @asynccontextmanager
    async def turn(self, tell: Callable[..., None]) -> AsyncIterator[None]:
        """Hold the file; until it is free, ``tell`` hears how far its resume is."""
        with self._heard_by(tell):
            await self._turn.acquire()
        self._last = None
        try:
            yield
        finally:
            self._turn.release()

    @contextmanager
    def _heard_by(self, tell: Callable[..., None]) -> Iterator[None]:
        self._listeners.append(tell)
        if self._last is not None:
            tell(**self._last)
        try:
            yield
        finally:
            self._listeners.remove(tell)


@dataclass
class _Turn:
    """The session files that one resume holds."""

    keys: frozenset[str]
    over: bool = False


# By session file, for as long as one resumes it or waits for that.
_files: WeakValueDictionary[str, FileResumes] = WeakValueDictionary()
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
    if not keys:
        yield False
        return
    files = [_files.setdefault(key, FileResumes()) for key in keys]
    waited = any(file.busy for file in files)
    tell = reporter()

    def report(phase: str, done: int | None, total: int | None) -> None:
        tell(phase, done, total)
        for file in files:
            file.report(phase, done, total)

    async with AsyncExitStack() as stack:
        # Always in the same order, so that two teams never wait for each other.
        for file in files:
            await stack.enter_async_context(file.turn(tell))
        turn = _Turn(frozenset(keys))
        before = _mine.set((*_mine.get(), turn))
        try:
            with progress_sink(report):
                yield waited
        finally:
            turn.over = True
            _mine.reset(before)


__all__ = ["FileResumes", "one_resume"]
