"""Ends a step of a package that never gives the event loop back.

Python code can be ended between two of its instructions. A call that waits in the
system cannot: it is ended as it comes back.
"""

import ctypes
import dis
import os
import sys
from types import FrameType

from kohakuterrarium.utils import loop_steps
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.loop_steps import KT_FOLDER, Ended, step_of

logger = get_logger(__name__)

# One call of the system may take so many times longer than running code.
WAITING_TIMES = 10
# A place that did not change for so long is one call.
_STILL_SECONDS = 5.0
_AGAIN_SECONDS = 1.0
_DEBUGGERS = ("bdb.py", "pdb.py")


class StepEnding:
    """Looks at the step of one thread again and again, and ends it after ``seconds``.

    0 never ends one. The time is counted in looks, so that a computer that slept adds
    none.
    """

    def __init__(self, seconds: float) -> None:
        self._limit = seconds
        self._step: loop_steps.Step | None = None

    def look(self, thread: int, passed: float) -> None:
        """Look at ``thread``, ``passed`` seconds after the last time."""
        step = step_of(thread)
        if not self._limit or step is None or not step.part.ends:
            self._step = None
            return
        if step is not self._step:
            self._step, self._place = step, None
            self._age = self._still = 0.0
            self._due = self._limit
        frame = sys._current_frames().get(thread)
        if frame is None:
            return
        place = (id(frame), frame.f_lasti)
        same = place == self._place and _in_call(frame)
        self._still = self._still + passed if same else 0.0
        self._place = place
        self._age += passed
        waits = self._still >= _STILL_SECONDS
        due = max(self._due, self._limit * WAITING_TIMES) if waits else self._due
        if self._age < due or not _may_end(frame):
            return
        self._due = self._age + _AGAIN_SECONDS
        logger.warning(
            "Ending code that does not let anything else run",
            part=step.part.name,
            hook=step.part.hook,
            seconds=round(self._age),
        )
        step.break_off(lambda: _throw(thread, Ended), lambda: _throw(thread, None))


def _throw(thread: int, error: type[BaseException] | None) -> None:
    """Raise ``error`` in ``thread`` at its next instruction; None takes one back."""
    wanted = None if error is None else ctypes.py_object(error)
    ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(thread), wanted)


def _in_call(frame: FrameType) -> bool:
    code = frame.f_code.co_code
    return "CALL" in dis.opname[code[frame.f_lasti]] if frame.f_lasti >= 0 else False


def _may_end(frame: FrameType | None) -> bool:
    """Whether the code of the part itself runs: no call into KT, no import, no debugger."""
    files = []
    while frame is not None and frame.f_code.co_filename != loop_steps.__file__:
        files.append(frame.f_code.co_filename)
        frame = frame.f_back
    # KT calls the part: its own frames around that do not count.
    while files and files[-1].startswith(KT_FOLDER):
        files.pop()
    return bool(files) and not any(
        file.startswith((KT_FOLDER, "<frozen importlib"))
        or os.path.basename(file) in _DEBUGGERS
        or "pydevd" in file
        for file in files
    )


__all__ = ["StepEnding", "WAITING_TIMES"]
