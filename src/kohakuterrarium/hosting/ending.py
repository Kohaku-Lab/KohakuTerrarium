"""How long the end of a server may take, for the server and for whoever ends it."""

import contextlib
import logging
import os
import sys
import threading
import time
from collections.abc import Iterator
from typing import Any

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# For requests that are still open; after that the server saves the sessions.
REQUESTS_SECONDS = 3
# The same on a phone, where the page is gone already and the system waits only briefly.
PHONE_REQUESTS_SECONDS = 1
# For all of it; whoever waits may kill the server then.
END_SECONDS = 15.0
# For threads that still wait for something, a network folder that is gone perhaps, once
# everything is saved.
THREADS_SECONDS = 2.0
_LOOK_SECONDS = 0.05

# Whether this process is one command of the user, and ends with it.
_one_command = False


def wait_ended(server: Any) -> None:
    """Wait until a server that runs in a thread, and was asked to end, has saved."""
    thread: threading.Thread | None = getattr(server, "_kt_thread", None)
    saved: threading.Event | None = getattr(server, "saved", None)
    if thread is None:
        return
    until = time.monotonic() + END_SECONDS
    while thread.is_alive() and time.monotonic() < until:
        if saved is not None and saved.is_set():
            return
        thread.join(_LOOK_SECONDS)


def end_process_soon(code: int = 0, seconds: float = THREADS_SECONDS) -> None:
    """End this process after ``seconds``, whatever its threads wait for.

    For a process of its own that has saved everything and is on its way out: it ends
    sooner when no thread holds it.
    """
    last = threading.Timer(seconds, _leave, args=(code,))
    last.daemon = True
    last.start()


@contextlib.contextmanager
def one_command() -> Iterator[None]:
    """While it holds, this process runs one command and ends with it."""
    global _one_command
    before, _one_command = _one_command, True
    try:
        yield
    finally:
        _one_command = before


def end_command_soon(code: int) -> None:
    """:func:`end_process_soon` for a process that is one command, else nothing."""
    if _one_command:
        end_process_soon(code)


def _leave(code: int) -> None:
    logger.warning("the process ends without its last threads", waiting_in=_held_in())
    logging.shutdown()
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, OSError, ValueError):
            stream.flush()
    os._exit(code)


def _held_in() -> str:
    """Where the threads are that keep this process from ending."""
    frames, found = sys._current_frames(), []
    for thread in threading.enumerate():
        frame = frames.get(thread.ident)
        if thread.daemon or thread is threading.main_thread() or frame is None:
            continue
        found.append(f"{thread.name}: {frame.f_code.co_filename}:{frame.f_lineno}")
    return ", ".join(found) or "nothing known"


__all__ = [
    "END_SECONDS",
    "PHONE_REQUESTS_SECONDS",
    "REQUESTS_SECONDS",
    "THREADS_SECONDS",
    "end_command_soon",
    "end_process_soon",
    "one_command",
    "wait_ended",
]
