"""The earlier message of a chat that a message of the user answers.

A client puts it first in the message, as a file part with ``POINTING_MIME`` whose content
is a JSON object: ``target`` ``"message"``, ``by`` (``"creature"`` or ``"user"``), ``turn``,
and what is told of it: ``text``, its beginning, or with ``chosen`` the part the user
selected; ``name``, who wrote it when that was another person; ``files`` and ``tools`` by
name for one without words, a tool with how often it was called; ``after``, how the user's
message before it begins.

The web page has the same in ``state/message/answered.js``.
"""

import json
from typing import Any

from kohakuterrarium.utils.wording.plain import plain_text

POINTING_MIME = "application/vnd.kt.pointing+json"
TARGET = "message"
# The most characters of a beginning, of a selected part, and of a name or ``after``.
BEGINS, CHOSEN, SHORT = 160, 400, 80
# A text of fewer characters is told with the message before it.
TOO_FEW = 40
_MOST_NAMES = 6


def one_line(text: Any, most: int) -> str:
    """``text`` on one line, cut at ``most`` characters."""
    line = " ".join(text.split()) if isinstance(text, str) else ""
    return line if len(line) <= most else line[: most - 1].rstrip() + "…"


def quote_of(
    by: str, text: str, turn: int | None = None, **more: Any
) -> dict[str, Any]:
    """What an answer tells of the message ``text``; ``more`` are the other fields."""
    begins = one_line(plain_text(text), BEGINS)
    after = more.pop("after", "")
    said = {
        "target": TARGET,
        "by": by,
        "turn": turn,
        "text": begins,
        "after": one_line(plain_text(after), SHORT) if len(begins) < TOO_FEW else "",
        **more,
    }
    return {key: value for key, value in said.items() if value}


def part_of_quote(said: dict[str, Any]) -> dict[str, Any]:
    """What :func:`answered_in` gave, as a part of a message again."""
    content = json.dumps(said, ensure_ascii=False)
    file = {"name": answered_words(said), "mime": POINTING_MIME, "content": content}
    return {"type": "file", "file": {**file, "encoding": "utf-8", "is_inline": True}}


def answered_in(part: Any) -> dict[str, Any] | None:
    """What ``part`` of a message, typed or as a dict, tells of the message it answers."""
    if isinstance(part, dict):
        file = part.get("file")
        file = file if isinstance(file, dict) else {}
        mime, content = file.get("mime"), file.get("content")
    else:
        mime, content = getattr(part, "mime", None), getattr(part, "content", None)
    if mime != POINTING_MIME or not isinstance(content, str):
        return None
    try:
        said = json.loads(content)
    except ValueError:
        return None
    is_answer = isinstance(said, dict) and said.get("target") == TARGET
    return said if is_answer else None


def split_answered(content: Any) -> tuple[dict[str, Any] | None, Any]:
    """The message that ``content`` answers, or None, and ``content`` without it."""
    if not isinstance(content, list):
        return None, content
    found = [answered_in(part) for part in content]
    rest = [part for part, said in zip(content, found) if said is None]
    quote = next(filter(None, found), None)
    return (quote, rest) if quote else (None, content)


def answered_words(said: dict[str, Any]) -> str:
    """What is shown of the answered message: its words, else what is in it."""
    if text := one_line(said.get("text"), CHOSEN):
        return text
    return ", ".join(_names(said, "files") or _names(said, "tools"))


def answered_line(said: dict[str, Any]) -> str:
    """The line that stands above the answer where plain text is shown."""
    return f"↳ {answered_words(said)}".rstrip()


def told_answered(said: dict[str, Any]) -> str:
    """What the model reads: which message the user answers, by how it begins."""
    whose = "your message"
    if said.get("by") == "user":
        name = _quotable(said.get("name"), SHORT)
        whose = f"the earlier message of {name}" if name else "their own message"
    if text := _quotable(said.get("text"), CHOSEN):
        part = "this part of " if said.get("chosen") else ""
        told = f'{part}{whose}: "{text}"'
    elif files := _names(said, "files"):
        told = f"{whose} with {', '.join(files)}"
    elif calls := _names(said, "tools"):
        told = f"{whose} that called {', '.join(calls)}"
    else:
        told = f"{whose} without words"
    if after := _quotable(said.get("after"), SHORT):
        told += f', written after "{after}"'
    return f"[The user replies to {told}]"


def _quotable(value: Any, most: int) -> str:
    return one_line(value, most).replace('"', "'")


def _names(said: dict[str, Any], key: str) -> list[str]:
    given = said.get(key)
    names = (
        [_quotable(name, SHORT) for name in given] if isinstance(given, list) else []
    )
    return [name for name in names if name][:_MOST_NAMES]


__all__ = [
    "POINTING_MIME",
    "TARGET",
    "answered_in",
    "answered_line",
    "answered_words",
    "one_line",
    "part_of_quote",
    "quote_of",
    "split_answered",
    "told_answered",
]
