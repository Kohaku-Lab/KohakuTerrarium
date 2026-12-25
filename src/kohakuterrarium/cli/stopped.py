"""A run that is stopped from outside: by Ctrl+C, or by a system that asks it to end."""

import signal
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from types import FrameType

from kohakuterrarium.cli.words import say

INTERRUPTED = 130
# ``timeout``, ``docker stop``, systemd and a cancelled CI job; a terminal that closes;
# Ctrl+Break.
_ASK_TO_END = ("SIGTERM", "SIGHUP", "SIGBREAK")


class StoppedRun:
    """How a run ends that is stopped: what it began ends with it, and its session is saved.

    ``by_script`` is a run whose exit code and output a script reads.
    """

    def __init__(self, *, by_script: bool = False) -> None:
        self.by_script = by_script
        self._code = INTERRUPTED

    @contextmanager
    def watched(self, *, signals: bool = True) -> Iterator[None]:
        """Let the signals that ask a process to end do what Ctrl+C does.

        One that the caller ignores, as ``nohup`` does, stays ignored.
        """
        before = {}
        if signals and threading.current_thread() is threading.main_thread():
            for name in _ASK_TO_END:
                number = getattr(signal, name, None)
                if number and signal.getsignal(number) is signal.SIG_DFL:
                    before[number] = signal.signal(number, self._end)
        try:
            yield
        finally:
            for number, handler in before.items():
                signal.signal(number, handler)

    def _end(self, number: int, frame: FrameType | None) -> None:
        if number != getattr(signal, "SIGBREAK", None):
            self._code = 128 + number
        interrupt = signal.getsignal(signal.SIGINT)
        if not callable(interrupt):
            raise KeyboardInterrupt
        interrupt(signal.SIGINT, frame)

    def told(self) -> int:
        """Say that the run was interrupted; its exit code."""
        if not self.by_script:
            print(say("\nInterrupted"))
            return 0
        print(say("Interrupted"), file=sys.stderr)
        return self._code


__all__ = ["INTERRUPTED", "StoppedRun"]
