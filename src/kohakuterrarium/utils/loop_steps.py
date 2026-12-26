"""Which part of a package has the event loop, and for how long.

Every creature of a process shares one loop. Code of KT itself is not followed; a part
from outside runs in steps, from one ``await`` to the next, and each step has its part
for whoever looks from another thread.
"""

import inspect
import os
import time
import types
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from pathlib import Path
from threading import get_ident
from typing import Any

from kohakuterrarium.errors import HeldUpError

# A part that has the loop this long within a window is told of, once.
HELD_SECONDS = 3.0
WINDOW_SECONDS = 60.0
_SHORT = 0.02

KT_FOLDER = f"{Path(__file__).resolve().parents[1]}{os.sep}"
_PYTHON_FOLDER = f"{Path(os.__file__).parent}{os.sep}"

# Hears a note for the user, and the object it is about.
Tell = Callable[[dict[str, Any], Any], None]


class Ended(BaseException):
    """Raised in the thread of a step that does not end by itself."""


def module_of(about: Any) -> str:
    """The module that the code of a tool, a plugin or another part is written in."""
    return getattr(getattr(about, "function", type(about)), "__module__", "") or ""


@dataclass(eq=False)
class Part:
    """A tool, one hook of a plugin, or another part that KT calls.

    ``ends`` says whether a step of it that never ends may be ended.
    """

    name: str
    about: Any
    hook: str = ""
    tell: Tell | None = None
    ends: bool = True
    _since: float = field(default=0.0, init=False)
    _held: float = field(default=0.0, init=False)
    _told: bool = field(default=False, init=False)

    def count(self, seconds: float, now: float) -> None:
        """Add a step that took ``seconds``, and tell of a part that takes too many."""
        if now - self._since > WINDOW_SECONDS:
            self._since, self._held = now - seconds, 0.0
        self._held += seconds
        if self._told or self.tell is None or self._held < HELD_SECONDS:
            return
        self._told = True
        note = {"kind": "held_up", "part": self.name, "seconds": round(self._held)}
        self.tell({**note, "hook": self.hook} if self.hook else note, self.about)


def is_own(about: Any) -> bool:
    """Whether ``about`` is a part of KT itself."""
    return module_of(about).partition(".")[0] == "kohakuterrarium"


def part(name: str, about: Any, **more: Any) -> Part | None:
    """The part ``about`` is, or None for one of KT itself."""
    return None if is_own(about) else Part(name, about, **more)


class Step:
    """One stretch of a part's code between two waits."""

    __slots__ = ("part", "thread", "_outer", "_since", "_let_go")

    def __init__(self, of: Part) -> None:
        self.part = of
        self.thread = get_ident()
        self._let_go: Callable[[], None] | bool | None = None

    def begin(self) -> None:
        self._outer = _steps.get(self.thread)
        self._since = time.perf_counter()
        _steps[self.thread] = self

    def end(self) -> float:
        """Leave the step; what was raised for it reaches nobody else.

        Returns how long it took. Safe to call twice.
        """
        now = time.perf_counter()
        if _steps.get(self.thread) is self:
            if self._outer is None:
                del _steps[self.thread]
            else:
                _steps[self.thread] = self._outer
        while self._let_go is not None:
            try:
                while self._let_go is True:
                    time.sleep(0.001)
                if self._let_go is not None:
                    self._let_go()
                self._let_go = None
            except Ended:
                continue
        return now - self._since

    def break_off(self, throw: Callable[[], None], let_go: Callable[[], None]) -> None:
        """From another thread: ``throw`` :class:`Ended` into this step if it still runs.

        ``let_go`` takes back what has not arrived yet.
        """
        self._let_go = True
        if _steps.get(self.thread) is self:
            throw()
        self._let_go = let_go


# Thread -> the innermost step it is in.
_steps: dict[int, Step] = {}


def step_of(thread: int) -> Step | None:
    """The step that ``thread`` is in now."""
    return _steps.get(thread)


def _place(ended: Ended) -> str:
    """Where the code was, as ``folder/file.py:line``."""
    places, trace = [], ended.__traceback__
    while trace is not None:
        file = trace.tb_frame.f_code.co_filename
        python = file.startswith(_PYTHON_FOLDER) and "site-packages" not in file
        if not python and not file.startswith((KT_FOLDER, "<")):
            places.append(f"{'/'.join(Path(file).parts[-3:])}:{trace.tb_lineno}")
        trace = trace.tb_next
    return places[-1] if places else ""


def run_step(
    of: Part | None, call: Callable[..., Any], *args: Any, **kwargs: Any
) -> Any:
    """What ``call`` returns; HeldUpError when it had to be ended."""
    if of is None:
        return call(*args, **kwargs)
    step, seconds = Step(of), 0.0
    try:
        try:
            step.begin()
            return call(*args, **kwargs)
        finally:
            seconds = step.end()
    except Ended as ended:
        seconds = step.end()
        raise HeldUpError(seconds, _place(ended)) from None
    finally:
        if seconds > _SHORT:
            of.count(seconds, time.monotonic())


async def _called(call: Callable[..., Any], args: tuple, kwargs: dict) -> Any:
    result = call(*args, **kwargs)
    return await result if inspect.isawaitable(result) else result


@types.coroutine
def _stepped(of: Part, work: Coroutine[Any, Any, Any]) -> Any:
    go_on, value = work.send, None
    while True:
        try:
            wanted = run_step(of, go_on, value)
        except StopIteration as done:
            return done.value
        try:
            value = yield wanted
            go_on = work.send
        except GeneratorExit:
            work.close()
            raise
        except BaseException as error:
            go_on, value = work.throw, error


async def in_steps(
    of: Part | None, call: Callable[..., Any], *args: Any, **kwargs: Any
) -> Any:
    """What ``call`` returns or its awaitable gives; HeldUpError when it had to be ended."""
    work = _called(call, args, kwargs)
    return await (work if of is None else _stepped(of, work))


__all__ = [
    "Ended",
    "KT_FOLDER",
    "Part",
    "Step",
    "Tell",
    "in_steps",
    "is_own",
    "module_of",
    "part",
    "run_step",
    "step_of",
]
