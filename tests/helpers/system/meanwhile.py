"""What another thread does between any two steps of a function, in one thread and always
at the same places."""

import dis
import os
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from types import CodeType, FrameType
from typing import Any

import kohakuterrarium

_KT = os.path.dirname(kohakuterrarium.__file__)
_STEP = dis.opmap["FOR_ITER"]
# Each code by its id, which is much faster than its hash, and where it takes the next
# item of a loop.
_known: dict[int, tuple[CodeType, frozenset[int]]] = {}


def _steps(code: CodeType) -> frozenset[int]:
    known = _known.get(id(code))
    if known is None:
        found = code.co_code
        steps = (at for at in range(0, len(found), 2) if found[at] == _STEP)
        known = _known[id(code)] = code, frozenset(steps)
    return known[1]


@contextmanager
def meanwhile(change: Callable[[], None], *packages: str) -> Iterator[None]:
    """Call ``change`` before each line that runs in these ``packages`` of KT inside the
    block, and before each step of their loops."""
    traced = tuple(os.path.join(_KT, package) for package in packages)

    def look(frame: FrameType, event: str, _arg: Any) -> Any:
        if event == "call":
            if not frame.f_code.co_filename.startswith(traced):
                return None
            frame.f_trace_opcodes = bool(_steps(frame.f_code))
        elif event == "line" or (
            event == "opcode" and frame.f_lasti in _steps(frame.f_code)
        ):
            change()
        return look

    before = sys.gettrace()
    sys.settrace(look)
    try:
        yield
    finally:
        sys.settrace(before)
