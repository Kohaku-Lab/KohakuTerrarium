"""One resume of a saved session at a time, whoever asks for it.

The page, a program, an agent that manages KT and the return after a restart all take
their turn here. Who comes second hears how far the first is and then finds the
session running. A deletion comes before them all: a resume gives way to it, and a
return by itself also to a user who does not want that one back.
"""

import asyncio
from collections.abc import AsyncIterator, Callable, Coroutine, Iterator
from contextlib import AsyncExitStack, asynccontextmanager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar
from weakref import WeakValueDictionary

from kohakuterrarium.session.files import session_key
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import progress_sink, reporter

logger = get_logger(__name__)
T = TypeVar("T")

# So long a deletion waits for a resume that clears up after itself.
CLEAR_UP_SECONDS = 60.0


class GaveWayError(RuntimeError):
    """A resume ended because the session files of ``keys`` are being deleted.

    One by itself also because they are to stay as they are.
    """

    def __init__(self, keys: frozenset[str]) -> None:
        super().__init__("The session was deleted meanwhile")
        self.keys = keys


class FileResumes:
    """The resumes of one session file: one at a time, heard by all who wait for it."""

    def __init__(self) -> None:
        self._turn = asyncio.Lock()
        self._listeners: list[Callable[..., None]] = []
        self._last: dict[str, Any] | None = None
        # How many deletions want it, and whether it is not to come back by itself.
        self.deletions = 0
        self.stays = False
        # What the resume that holds it does now, and whether that goes by itself.
        self.steps: dict[asyncio.Task, bool] = {}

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
            await self.take()
        self._last = None
        try:
            yield
        finally:
            self.give_back()

    async def take(self) -> None:
        """Wait for the file and hold it."""
        await self._turn.acquire()

    def give_back(self) -> None:
        self.stays = False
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
    """The session files that one resume, or a deletion, holds."""

    files: dict[str, FileResumes] = field(default_factory=dict)
    over: bool = False

    def unwanted(self) -> frozenset[str]:
        """The files of it that this resume is not to bring back any more."""
        by_itself = _by_itself.get()
        return frozenset(
            key
            for key, one in self.files.items()
            if one.deletions or (by_itself and one.stays)
        )


# By session file, for as long as one resumes it or waits for that.
_files: WeakValueDictionary[str, FileResumes] = WeakValueDictionary()
# The turns that the running code is a part of.
_mine: ContextVar[tuple[_Turn, ...]] = ContextVar("resume_turns", default=())
# Whether nobody asked for what the running code resumes.
_by_itself: ContextVar[bool] = ContextVar("resume_by_itself", default=False)


@asynccontextmanager
async def one_resume(*paths: str | Path) -> AsyncIterator[bool]:
    """Hold the sessions of ``paths`` against every other resume of them.

    Gives whether another one had to end first: what was read of the sessions before
    may not hold any more. A step inside of a turn may ask for the same files again.
    """
    keys = sorted({session_key(path) for path in paths} - _held_already())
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
        with progress_sink(report), _as_mine(dict(zip(keys, files, strict=True))):
            yield waited


def _held_already() -> set[str]:
    """The files of the turns that the running code is a part of."""
    return {key for turn in _mine.get() if not turn.over for key in turn.files}


@contextmanager
def _as_mine(files: dict[str, FileResumes]) -> Iterator[None]:
    turn = _Turn(files)
    before = _mine.set((*_mine.get(), turn))
    try:
        yield
    finally:
        turn.over = True
        _mine.reset(before)


@contextmanager
def by_itself() -> Iterator[None]:
    """What is resumed here gives way to :func:`leave_as_it_is` as well."""
    before = _by_itself.set(True)
    try:
        yield
    finally:
        _by_itself.reset(before)


def leave_as_it_is(path: str | Path) -> None:
    """End the return by itself of a session; who resumes it by hand goes on."""
    if (file := _files.get(session_key(path))) is None:
        return
    file.stays = True
    for step in [one for one, alone in file.steps.items() if alone]:
        step.cancel()


async def giving_way(work: Coroutine[Any, Any, T]) -> T:
    """Do a step of a resume that ends when one of its sessions is not wanted.

    ``work`` is cancelled then and clears up after itself; raises
    :class:`GaveWayError`.
    """
    turns = [turn for turn in _mine.get() if not turn.over]
    files = [one for turn in turns for one in turn.files.values()]

    def unwanted() -> frozenset[str]:
        return frozenset().union(*(turn.unwanted() for turn in turns))

    if gone := unwanted():
        work.close()
        raise GaveWayError(gone)
    step = asyncio.ensure_future(work)
    for one in files:
        one.steps[step] = _by_itself.get()
    try:
        return await step
    except asyncio.CancelledError:
        if step.cancelled() and (gone := unwanted()):
            raise GaveWayError(gone) from None
        raise
    finally:
        for one in files:
            one.steps.pop(step, None)


@asynccontextmanager
async def one_deletion(*paths: str | Path) -> AsyncIterator[None]:
    """Hold the sessions of ``paths`` to delete them; their resumes give way.

    One that does not end within :data:`CLEAR_UP_SECONDS` is waited for no longer. A
    step inside of a turn may ask for the same files again.
    """
    keys = sorted({session_key(path) for path in paths} - _held_already())
    files = {key: _files.setdefault(key, FileResumes()) for key in keys}
    for one in files.values():
        one.deletions += 1
        for step in tuple(one.steps):
            step.cancel()
    until = asyncio.get_running_loop().time() + CLEAR_UP_SECONDS
    held: dict[str, FileResumes] = {}
    try:
        for key, one in files.items():
            left = until - asyncio.get_running_loop().time()
            try:
                await asyncio.wait_for(one.take(), max(left, 0))
            except asyncio.TimeoutError:
                logger.warning("a resume does not end for a deletion", file=key)
                continue
            held[key] = one
        with _as_mine(held):
            yield
    finally:
        for one in held.values():
            one.give_back()
        for one in files.values():
            one.deletions -= 1


__all__ = [
    "FileResumes",
    "GaveWayError",
    "by_itself",
    "giving_way",
    "leave_as_it_is",
    "one_deletion",
    "one_resume",
]
