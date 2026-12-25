"""A copy of this process that takes the orders of ``program`` (blocking, not on Windows).

It is for a KT that has no Python program to start, as inside the app of a phone.
"""

import gc
import os
import select
import signal
import sqlite3
from collections.abc import Callable
from contextlib import closing, suppress
from typing import BinaryIO

from kohakuterrarium.session.vault.apart import program

# What the copy says once it can use SQLite, and how many seconds that may take.
READY = b"+"
READY_SECONDS = 2.0
_ATTEMPTS = 3
_OPEN_FILES = ("/proc/self/fd", "/dev/fd")


class Branched:
    """The copy as :class:`subprocess.Popen` would show it, as far as orders need it."""

    def __init__(self, pid: int, stdin: BinaryIO, stdout: BinaryIO) -> None:
        self._pid = pid
        self._code: int | None = None
        self.stdin = stdin
        self.stdout = stdout

    def __enter__(self) -> "Branched":
        return self

    def __exit__(self, *_exc: object) -> None:
        with suppress(OSError):
            self.stdin.close()
        self.stdout.close()
        self._wait(0)

    def poll(self) -> int | None:
        return self._wait(os.WNOHANG)

    def kill(self) -> None:
        if self.poll() is None:
            with suppress(ProcessLookupError):
                os.kill(self._pid, signal.SIGKILL)

    def _wait(self, how: int) -> int | None:
        if self._code is None:
            try:
                pid, status = os.waitpid(self._pid, how)
            except ChildProcessError:
                pid, status = self._pid, 0
            if pid:
                self._code = os.waitstatus_to_exitcode(status)
        return self._code


def branch(busy: float) -> Branched:
    """Start the copy; an :class:`OSError` when none can be had.

    A lock that another thread held in that moment stays held in the copy. One that
    cannot use SQLite therefore is ended, and another one is made.
    """
    for _ in range(_ATTEMPTS):
        copy = _branch(lambda source, target: _serve(busy, source, target))
        is_ready = False
        try:
            is_ready = _says_ready(copy)
        finally:
            if not is_ready:
                copy.kill()
                copy.__exit__()
        if is_ready:
            return copy
    raise OSError("no copy of this process can read a session file")


def _says_ready(copy: Branched) -> bool:
    answer = select.poll()
    answer.register(copy.stdout, select.POLLIN)
    return bool(answer.poll(READY_SECONDS * 1000)) and copy.stdout.read(1) == READY


def _serve(busy: float, source: BinaryIO, target: BinaryIO) -> None:
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("SELECT 1").fetchone()
    target.write(READY)
    target.flush()
    program.serve(busy, source, target)


def _branch(work: Callable[[BinaryIO, BinaryIO], None]) -> Branched:
    read_orders, orders = os.pipe()
    try:
        answers, write_answers = os.pipe()
    except OSError:
        os.close(read_orders)
        os.close(orders)
        raise
    # What is thrown away in the copy may belong to a library that cannot work there.
    collects = gc.isenabled()
    gc.disable()
    try:
        pid = os.fork()
        if not pid:
            _live_as_the_copy(work, (read_orders, write_answers), (orders, answers))
    except OSError:
        for end in (orders, answers):
            os.close(end)
        raise
    finally:
        if collects:
            gc.enable()
        os.close(read_orders)
        os.close(write_answers)
    return Branched(pid, os.fdopen(orders, "wb"), os.fdopen(answers, "rb"))


def _live_as_the_copy(
    work: Callable[[BinaryIO, BinaryIO], None],
    own: tuple[int, int],
    others: tuple[int, int],
) -> None:
    """Do the work and end, whatever happens; nothing of the process around it runs."""
    code = 1
    try:
        for end in others:
            os.close(end)
        _keep_open({0, 1, 2, *own})
        work(os.fdopen(own[0], "rb"), os.fdopen(own[1], "wb"))
        code = 0
    finally:
        os._exit(code)


def _keep_open(kept: set[int]) -> None:
    """Close every file but these: no pipe and no port stays open with the copy."""
    folder = next((name for name in _OPEN_FILES if os.path.isdir(name)), None)
    for name in os.listdir(folder) if folder else ():
        if int(name) not in kept:
            with suppress(OSError):
                os.close(int(name))
