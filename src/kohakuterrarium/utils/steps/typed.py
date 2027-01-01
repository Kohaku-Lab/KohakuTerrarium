"""The arguments of a screen call without what it types, which may be a login."""

import json
import re
from collections.abc import Mapping
from typing import Any

from kohakuterrarium.utils.steps.words import BROWSER, COMPUTER, KIND_WORDS, LIST_WORDS

DOTS = "••••••"
_TOOLS = frozenset({"browser_act", "computer_do"})
# Each tool takes the words of the other too.
_LISTS = frozenset(LIST_WORDS[BROWSER] + LIST_WORDS[COMPUTER])
_KINDS = tuple(dict.fromkeys(KIND_WORDS[BROWSER] + KIND_WORDS[COMPUTER]))
_TYPING = frozenset({"type", "dialog"})
# The text of a step in a line that tells of a call; the line may end within it.
_IN_LINE = re.compile(
    r"""(["']text["']\s*:\s*)(["'])(?:\\.|(?!\2)[^\\])*\\?(\2|$)""", re.DOTALL
)


def without_typed(tool: str, args: Any) -> Any:
    """``args`` of a call of ``tool`` with dots for the text that goes into the screen.

    Steps that cannot be read are dots as a whole. Other tools keep their arguments.
    """
    if tool not in _TOOLS:
        return args
    if not isinstance(args, Mapping):
        return DOTS if args else args
    return {k: _hidden(v) if k in _LISTS else v for k, v in args.items()}


def line_without_typed(tool: str, line: Any) -> str:
    """``line``, which tells of a call of ``tool``, with dots for the texts in it.

    Sessions of earlier versions keep such lines with what was typed.
    """
    line = str(line or "")
    return _IN_LINE.sub(rf"\1\2{DOTS}\3", line) if tool in _TOOLS else line


def _hidden(steps: Any) -> Any:
    if isinstance(steps, str):
        try:
            steps = json.loads(steps)
        except ValueError:
            return DOTS if steps.strip() else steps
    if isinstance(steps, Mapping):
        return _step(steps)
    if isinstance(steps, (list, tuple)):
        return [_step(one) if isinstance(one, Mapping) else one for one in steps]
    return steps


def _step(step: Mapping[str, Any]) -> dict[str, Any]:
    kinds = {str(step[word]).lower() for word in _KINDS if step.get(word)}
    shown = {k: _hidden(v) if k in _LISTS else v for k, v in step.items()}
    if shown.get("text") and (not kinds or kinds & _TYPING):
        shown["text"] = DOTS
    return shown


__all__ = ["DOTS", "line_without_typed", "without_typed"]
