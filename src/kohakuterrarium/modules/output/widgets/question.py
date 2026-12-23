"""The short form of a question that waits for the user, for lists of sessions."""

from typing import Any

MAX_TEXT = 200


def _first_line(text: Any) -> str:
    lines = (line.strip() for line in str(text or "").splitlines())
    return next((line for line in lines if line), "")[:MAX_TEXT]


def summarize_question(widget_id: str, spec: Any, title: str = "") -> dict[str, str]:
    """``{"id", "tool", "subagent", "text"}`` of one question.

    A tool approval has its ``tool`` and the start of the call as ``text``;
    any other question has only its first line.
    """
    spec = spec if isinstance(spec, dict) else {}
    tool, args = spec.get("tool"), spec.get("args")
    if tool and isinstance(args, list):
        text = ""
        for arg in args:
            value = _first_line(arg.get("value")) if isinstance(arg, dict) else ""
            if value:
                text = value if len(args) == 1 else f"{arg.get('name')}: {value}"
                break
        return {
            "id": widget_id,
            "tool": str(tool),
            "subagent": str(spec.get("subagent") or ""),
            "text": text[:MAX_TEXT],
        }
    text = _first_line(spec.get("prompt") or spec.get("title") or title)
    return {"id": widget_id, "tool": "", "subagent": "", "text": text}
