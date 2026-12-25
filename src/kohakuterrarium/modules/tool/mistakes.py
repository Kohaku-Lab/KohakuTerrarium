"""What a tool answers when its own code has a mistake in it, and where that is."""

from pathlib import Path
from traceback import walk_tb

import kohakuterrarium
from kohakuterrarium.utils.wording.carried import fault_text

_KT = Path(kohakuterrarium.__file__).parent
# What Python raises for code that is wrong, not for what the code was asked to do.
_MISTAKES = (
    ArithmeticError,
    AssertionError,
    AttributeError,
    ImportError,
    LookupError,
    NameError,
    SyntaxError,
    TypeError,
)


def mistake_place(fault: BaseException) -> tuple[str, int] | None:
    """File and line in the code of a tool that is not KT's own, where ``fault`` came up."""
    frames = [
        (frame.f_code.co_filename, line) for frame, line in walk_tb(fault.__traceback__)
    ]
    here = Path(__file__).parent
    while frames and here in Path(frames[0][0]).parents:
        frames.pop(0)
    if not frames or _KT in Path(frames[0][0]).parents:
        return None
    own = frames[0][0]
    return own, [line for file, line in frames if file == own][-1]


def tool_fault_text(fault: BaseException) -> str:
    """What ``fault`` says; for a mistake in the code also its kind, file and line."""
    text = fault_text(fault)
    place = mistake_place(fault) if isinstance(fault, _MISTAKES) else None
    if place is None:
        return text
    kind = type(fault).__name__
    said = text if text == kind else f"{kind}: {text}"
    return f"{said} ({Path(place[0]).name}, line {place[1]})"


def mistake_metadata(fault: BaseException) -> dict[str, int]:
    """The line in the file of the tool where ``fault`` came up, when there is one."""
    place = mistake_place(fault)
    return {"mistake_line": place[1]} if place else {}


__all__ = ["mistake_metadata", "mistake_place", "tool_fault_text"]
