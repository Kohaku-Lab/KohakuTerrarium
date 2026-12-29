"""Deadline-based waiting for tests that observe background work."""

import asyncio
import os
import time
from collections.abc import Awaitable, Callable
from typing import Any

DEFAULT_TIMEOUT = 40.0  # below the limit of a test, which ends its whole process


async def finish_within(awaitable: Awaitable[Any], what: str, limit: float) -> Any:
    """Await ``awaitable``; fail the test when it is still running after ``limit`` seconds.

    Whatever the call raises, a ``TimeoutError`` of its own included, reaches
    the caller unchanged; only the limit running out is reported as overrun.
    An overrun or cancelled wait cancels the call and waits for it to end.
    """
    task = asyncio.ensure_future(awaitable)
    try:
        done, _ = await asyncio.wait({task}, timeout=limit)
    except asyncio.CancelledError:
        task.cancel()
        await asyncio.wait({task})
        raise
    if not done:
        task.cancel()
        await asyncio.wait({task})
        raise AssertionError(f"{what} did not finish within {limit:g} s")
    return task.result()


async def wait_until(
    predicate: Callable[[], Any],
    *,
    timeout: float = DEFAULT_TIMEOUT,
    interval: float = 0.01,
    what: str = "condition",
) -> Any:
    """Return the first truthy ``predicate()`` result; fail once ``timeout`` passes.

    The failure names the longest time the event loop did not turn meanwhile.
    """
    asked = time.monotonic()
    deadline = asked + timeout
    still = 0.0
    while True:
        value = predicate()
        if value:
            return value
        now = time.monotonic()
        still = max(still, now - asked - interval)
        asked = now
        if now >= deadline:
            raise AssertionError(
                f"timed out after {timeout}s waiting for {what}"
                f" (longest standstill of the loop: {still:.1f}s)"
            )
        await asyncio.sleep(interval)


async def wait_for_answer(
    ask: Callable[[], Awaitable[Any]],
    fits: Callable[[Any], Any] = bool,
    *,
    what: str = "answer",
) -> Any:
    """The first answer of ``ask()`` that ``fits``, as :func:`wait_until` waits for one."""
    asked = time.monotonic()
    while not fits(answer := await ask()):
        if time.monotonic() - asked >= DEFAULT_TIMEOUT:
            raise AssertionError(f"timed out waiting for {what}; the last: {answer!r}")
        await asyncio.sleep(0.01)
    return answer


def unfinished_tasks() -> list[str]:
    """Every task of the running loop, with the calls that lead to what it awaits."""
    lines = []
    for task in asyncio.all_tasks():
        calls, waiting = [], task.get_coro()
        while waiting is not None:
            frame = getattr(waiting, "cr_frame", None) or getattr(
                waiting, "gi_frame", None
            )
            if frame is not None:
                code = frame.f_code
                calls.append(
                    f"{os.path.basename(code.co_filename)}:{frame.f_lineno} {code.co_name}"
                )
            waiting = getattr(waiting, "cr_await", None) or getattr(
                waiting, "gi_yieldfrom", None
            )
        lines.append(f"{task.get_name()}: {' > '.join(calls)}")
    return sorted(lines)


def wait_until_sync(
    predicate: Callable[[], Any],
    *,
    timeout: float = DEFAULT_TIMEOUT,
    interval: float = 0.01,
    what: str = "condition",
) -> Any:
    """Blocking twin of :func:`wait_until` for threaded or subprocess observation."""
    deadline = time.monotonic() + timeout
    while True:
        value = predicate()
        if value:
            return value
        if time.monotonic() >= deadline:
            raise AssertionError(f"timed out after {timeout}s waiting for {what}")
        time.sleep(interval)


def not_in_use(action: Callable[[], Any]) -> Callable[[], Any]:
    """``action`` for :func:`wait_until_sync`: False while a process has its file open.

    Windows neither reads nor renames a file that is being written.
    """

    def attempt() -> Any:
        try:
            return action()
        except PermissionError:
            return False

    return attempt


class LoopProbe:
    """A task that ticks every ``interval`` seconds; ``ticks`` counts the ticks so far.

    A blocked event loop shows as few ticks over a span many ``interval`` long.
    """

    def __init__(self, interval: float = 0.01) -> None:
        self.interval = interval
        self.ticks = 0
        self._task: asyncio.Task | None = None

    async def _tick(self) -> None:
        while True:
            await asyncio.sleep(self.interval)
            self.ticks += 1

    async def __aenter__(self) -> "LoopProbe":
        self._task = asyncio.create_task(self._tick())
        await asyncio.sleep(0)
        return self

    async def __aexit__(self, *_exc: Any) -> None:
        await asyncio.sleep(self.interval * 3)
        self._task.cancel()
        await asyncio.wait({self._task})
