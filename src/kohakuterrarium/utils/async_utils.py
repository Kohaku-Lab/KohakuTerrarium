"""Small helpers for tasks, their context variables, and blocking calls that may never return."""

import asyncio
import threading
from concurrent.futures import Future
from contextvars import ContextVar, Token
from typing import Any, Callable, TypeVar

T = TypeVar("T")


async def let_loop_run() -> None:
    """Let the tasks run whose timer or I/O came due while the caller computed."""
    # One pass collects what is due, one wakes the waiting task, one runs it.
    for _ in range(3):
        await asyncio.sleep(0)


async def end_tasks(*tasks: asyncio.Future[Any]) -> None:
    """Cancel ``tasks`` and wait until they have ended; how they ended is not told.

    A cancellation of the caller arrives here as it was sent. ``gather`` would raise one
    of its own, and the cancel scope of a request or a socket then does not know it.
    """
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.wait(tasks)
    for task in tasks:
        if not task.cancelled():
            task.exception()


async def cancel_tasks(tasks: set[asyncio.Task[Any]]) -> None:
    """Cancel and join a mutable set of owned tasks, then clear it."""
    pending = tuple(tasks)
    for task in pending:
        if not task.done():
            task.cancel()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)
    tasks.clear()


def start_in_daemon_thread(func: Callable[..., T], *args: Any) -> Future[T]:
    """
    Start a blocking call that may never return, on a daemon thread of its own.

    The call occupies no worker of a shared pool and does not delay interpreter
    exit. Its future cannot be cancelled.

    Args:
        func: Blocking function to run
        *args: Positional arguments

    Returns:
        Future of the function result
    """
    future: Future[T] = Future()
    future.set_running_or_notify_cancel()

    def run() -> None:
        try:
            result = func(*args)
        except BaseException as exc:
            future.set_exception(exc)
        else:
            future.set_result(result)

    threading.Thread(target=run, name="kt-blocking-call", daemon=True).start()
    return future


# A context variable, and what it is set to.
Setting = tuple[ContextVar[Any], Any]


class Bound:
    """``with bound:`` sets all ``settings`` and takes them back at its end.

    It may be entered again, and not inside itself; the steps of a stream enter it for
    each piece.
    """

    __slots__ = ("_settings", "_tokens")

    def __init__(self, *settings: Setting) -> None:
        self._settings = settings
        self._tokens: list[Token[Any]] = []

    def __enter__(self) -> None:
        self._tokens = [variable.set(value) for variable, value in self._settings]

    def __exit__(self, *_fault: object) -> None:
        for (variable, _), token in zip(reversed(self._settings), self._tokens[::-1]):
            variable.reset(token)
