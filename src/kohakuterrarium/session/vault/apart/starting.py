"""Start the program that takes the orders of ``program`` (blocking, not on Windows)."""

import sqlite3
import subprocess
import sys
from concurrent.futures import Future, InvalidStateError
from concurrent.futures import TimeoutError as NotYetError
from contextlib import suppress
from threading import Lock, Thread

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How long the system may take to start it, and how often it is asked to.
START_SECONDS = 10.0
_ATTEMPTS = 3
# A fork on macOS can keep the child from ever starting its program. Without
# ``close_fds`` Python has the system start it, and no copy of the process is made.
_CLOSE_FDS = sys.platform != "darwin"
# Two that start at once could each keep the other's pipes open there.
_one_starts = Lock()


def start(command: list[str]) -> subprocess.Popen:
    """The running program, with pipes for its input and output.

    An :class:`OSError` when it cannot be started, and a
    :class:`sqlite3.OperationalError` when the system does not get it started.
    """
    for _ in range(_ATTEMPTS):
        with _one_starts:
            child = _started(command)
        if child is not None:
            return child
        logger.warning("The process for a session file does not start")
    raise sqlite3.OperationalError("the process that reads the file does not start")


def _started(command: list[str]) -> subprocess.Popen | None:
    started: Future[subprocess.Popen] = Future()
    Thread(
        target=_start, args=(command, started), name="kt-start-apart", daemon=True
    ).start()
    try:
        return started.result(START_SECONDS)
    except NotYetError:
        return None if started.cancel() else started.result()


def _start(command: list[str], started: "Future[subprocess.Popen]") -> None:
    """Start it for ``started``; one that nobody waits for any more is ended."""
    pipe = subprocess.PIPE
    try:
        child = subprocess.Popen(command, stdin=pipe, stdout=pipe, close_fds=_CLOSE_FDS)
    except Exception as exc:  # noqa: BLE001 - whoever waits for it gets it
        with suppress(InvalidStateError):
            started.set_exception(exc)
        return
    try:
        started.set_result(child)
    except InvalidStateError:
        with child:
            child.kill()


__all__ = ["START_SECONDS", "start"]
