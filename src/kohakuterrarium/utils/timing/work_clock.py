"""Time limits on work that stand still while a person is waited for or the computer sleeps.

A limit measures its work with a :class:`WorkClock`. Code that asks a person
something wraps the wait in :func:`waiting_for_person`, which stops every clock
the asking task runs under (``asyncio`` tasks inherit them from their creator).
"""

import asyncio
import contextvars
from collections.abc import Awaitable, Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from typing import Any, Protocol, TypeVar

from kohakuterrarium.utils.timing.clock import awake

T = TypeVar("T")


class Pausable(Protocol):
    """Something that stands still between ``pause()`` and the matching ``resume()``."""

    def pause(self) -> None: ...

    def resume(self) -> None: ...


class WorkClock:
    """Seconds of work done since creation, without the paused stretches."""

    def __init__(self) -> None:
        self._spent = 0.0
        self._since = awake()
        self._pauses = 0
        self._listeners: list[Callable[[], None]] = []

    @property
    def paused(self) -> bool:
        return self._pauses > 0

    @property
    def spent(self) -> float:
        if self.paused:
            return self._spent
        return self._spent + awake() - self._since

    def pause(self) -> None:
        if not self.paused:
            self._spent = self.spent
        self._pauses += 1
        self._notify()

    def resume(self) -> None:
        if not self.paused:
            return
        self._pauses -= 1
        if not self.paused:
            self._since = awake()
        self._notify()

    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    @contextmanager
    def on_change(self, listener: Callable[[], None]) -> Iterator[None]:
        """Call ``listener`` at every pause and resume inside the block."""
        self._listeners.append(listener)
        try:
            yield
        finally:
            self._listeners.remove(listener)


class WaitGroup:
    """Passes the pauses of one piece of work on to everybody who waits for it.

    Two pieces of work may wait for each other: what comes back from a member
    while a pause is passed on is not counted again.
    """

    def __init__(self) -> None:
        self._pauses = 0
        self._members: list[Pausable] = []
        self._passing_on = False

    @property
    def paused(self) -> bool:
        return self._pauses > 0

    def pause(self) -> None:
        if self._passing_on:
            return
        self._pauses += 1
        if self._pauses == 1:
            self._pass_on("pause", self._members)

    def resume(self) -> None:
        if self._passing_on or not self.paused:
            return
        self._pauses -= 1
        if self._pauses == 0:
            self._pass_on("resume", self._members)

    def join(self, member: Pausable) -> None:
        self._members.append(member)
        if self.paused:
            self._pass_on("pause", [member])

    def leave(self, member: Pausable) -> None:
        self._members.remove(member)
        if self.paused:
            self._pass_on("resume", [member])

    def _pass_on(self, change: str, members: list[Pausable]) -> None:
        self._passing_on = True
        try:
            for member in list(members):
                getattr(member, change)()
        finally:
            self._passing_on = False

    def followed(self, *clocks: Pausable) -> AbstractContextManager[None]:
        """Pause ``clocks`` and the caller's own limits whenever this group pauses."""
        return self.pausing(*_SCOPES.get(), *clocks)

    @contextmanager
    def pausing(self, *members: Pausable) -> Iterator[None]:
        """Pause ``members`` whenever this group pauses."""
        for member in members:
            self.join(member)
        try:
            yield
        finally:
            for member in members:
                self.leave(member)


class Scope:
    """One piece of work that pauses ``target`` while something in it waits for a person,
    until it is closed. The work may be many blocks, one after the other."""

    def __init__(self, target: Pausable) -> None:
        self._target = target
        self.passes_on = isinstance(target, WaitGroup)
        self._open = True
        self._pauses = 0

    def pause(self) -> None:
        if self._open:
            self._pauses += 1
            self._target.pause()

    def resume(self) -> None:
        if self._pauses:
            self._pauses -= 1
            self._target.resume()

    @contextmanager
    def inside(self) -> Iterator[None]:
        """What is started in the block belongs to this work."""
        token = _SCOPES.set((*_SCOPES.get(), self))
        try:
            yield
        finally:
            _SCOPES.reset(token)

    def close(self) -> None:
        """The work is over: what goes on of it no longer affects the target."""
        self._open = False
        while self._pauses:
            self.resume()


_SCOPES: contextvars.ContextVar[tuple[Scope, ...]] = contextvars.ContextVar(
    "kt_work_clock_scopes", default=()
)


@contextmanager
def counting(target: Pausable) -> Iterator[None]:
    """Pause ``target`` whenever work started inside the block waits for a person.

    Work that outlives the block no longer affects ``target``.
    """
    scope = Scope(target)
    try:
        with scope.inside():
            yield
    finally:
        scope.close()


def waiting_for_person(attended: bool = True) -> AbstractContextManager[None]:
    """Stop the time limits of the current work for the length of the block.

    With ``attended`` false nobody can answer, and the limits keep running.
    """
    return _standing_still(_SCOPES.get() if attended else ())


def waiting_for_service() -> AbstractContextManager[None]:
    """Like :func:`waiting_for_person`, while a model's service does not answer.

    The limits of the work itself stop; who waits for a whole turn from outside
    (:class:`WaitGroup`) keeps the time that they gave.
    """
    return _standing_still([s for s in _SCOPES.get() if not s.passes_on])


@contextmanager
def _standing_still(scopes: Sequence[Scope]) -> Iterator[None]:
    for scope in scopes:
        scope.pause()
    try:
        yield
    finally:
        for scope in scopes:
            scope.resume()


async def within(
    work: Awaitable[T], seconds: float, *, clock: WorkClock | None = None
) -> T:
    """``asyncio.wait_for`` whose limit counts only the time ``clock`` runs.

    Raises:
        asyncio.TimeoutError: ``seconds`` of work are used up; ``work`` was cancelled.
    """
    clock = clock or WorkClock()
    changed = asyncio.Event()
    with counting(clock), clock.on_change(changed.set):
        task: asyncio.Future[Any] = asyncio.ensure_future(work)
        try:
            while not task.done():
                changed.clear()
                left = None if clock.paused else seconds - clock.spent
                if left is not None and left <= 0:
                    break
                await _first_of(task, changed, left)
        except asyncio.CancelledError:
            if task.done():
                raise
            task.cancel()
            return await _outcome(task)
        if task.done():
            return task.result()
        task.cancel()
        try:
            return await _outcome(task)
        except asyncio.CancelledError:
            raise asyncio.TimeoutError from None


async def _first_of(
    task: asyncio.Future[Any], changed: asyncio.Event, seconds: float | None
) -> None:
    """Return when ``task`` ends, ``changed`` is set or ``seconds`` have passed."""
    change = asyncio.ensure_future(changed.wait())
    try:
        await asyncio.wait(
            {task, change}, timeout=seconds, return_when=asyncio.FIRST_COMPLETED
        )
    finally:
        change.cancel()


async def _outcome(task: asyncio.Future[T]) -> T:
    """Wait for a cancelled ``task`` to end, passing further cancellations on to it."""
    while not task.done():
        try:
            await asyncio.wait({task})
        except asyncio.CancelledError:
            task.cancel()
    return task.result()
