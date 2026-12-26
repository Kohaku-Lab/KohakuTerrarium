"""The short form of a question that waits for the user, for lists of sessions."""

from itertools import takewhile
from typing import Any

from kohakuterrarium.modules.output.questions.deeds import NAMES, deed_of
from kohakuterrarium.modules.output.questions.model import short_answers

MAX_TEXT = 200


def _first_line(text: Any) -> str:
    lines = (line.strip() for line in str(text or "").splitlines())
    return next((line for line in lines if line), "")[:MAX_TEXT]


def _start(value: Any) -> str:
    """The first line of an argument; of a list of steps the whole first one."""
    lines = [line for line in str(value or "").splitlines() if line.strip()]
    if not lines or not lines[0].startswith("- "):
        return _first_line(value)
    of_first = takewhile(lambda line: line.startswith("  "), lines[1:])
    parts = [lines[0][2:].strip(), *(line.strip() for line in of_first)]
    return ", ".join(parts)[:MAX_TEXT]


def summarize_question(widget_id: str, spec: Any, title: str = "") -> dict[str, Any]:
    """``{"id", "tool", "subagent", "text"}`` of one question.

    A tool approval has its ``tool`` and the start of the call as ``text``;
    any other question has only its first line. ``args`` holds what names the deed
    of an approval (``deed_of``), where it has a name, ``choices`` the options of a
    question that is answered without its card (:func:`short_answers`).
    """
    spec = spec if isinstance(spec, dict) else {}
    tool, args = spec.get("tool"), spec.get("args")
    if tool and isinstance(args, list):
        values = (_start(arg.get("value")) for arg in args if isinstance(arg, dict))
        question = {
            "id": widget_id,
            "tool": str(tool),
            "subagent": str(spec.get("subagent") or ""),
            "text": next((value for value in values if value), ""),
        }
        if deed_of(str(tool), args)[1]:
            question["args"] = [
                {"name": arg["name"], "value": str(arg.get("value"))[:MAX_TEXT]}
                for arg in args
                if isinstance(arg, dict) and arg.get("name") in NAMES
            ]
        return question
    text = _first_line(spec.get("prompt") or spec.get("title") or title)
    question = {"id": widget_id, "tool": "", "subagent": "", "text": text}
    if (choices := short_answers(widget_id, spec)) is not None:
        question["choices"] = choices
    return question
