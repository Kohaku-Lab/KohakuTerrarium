"""What the creature was told of its question, in the words of the user."""

import re

from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.modules.output.questions.model import (
    NOT_NOW,
    RUN_THEM,
    RUNS,
    YES,
)

_PICKED = re.compile(r'picked "(.*)"')


def told(text: str) -> str:
    """The result of ``ask`` or a message that brings its answer, without its head."""
    first, line, rest = text.partition("\n")
    match first.removesuffix(RUNS).removesuffix(RUN_THEM):
        case first if first == YES:
            said = say("yes")
        case first if first == NOT_NOW:
            said = say("not now")
        case first if picked := _PICKED.fullmatch(first):
            said = picked[1]
        case first if first.startswith("(no answer yet; "):
            return say("not answered yet")
        case first if first.startswith("Asked, id "):
            return say("asked, it goes on meanwhile")
        case first:
            said = first
    return said + line + rest


__all__ = ["told"]
