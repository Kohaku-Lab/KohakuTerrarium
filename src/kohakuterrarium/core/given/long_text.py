"""A message that takes too much of the model's context: its ends, and a file with the rest.

Of its pictures the model gets as many as there is room for, and the names of the others.
"""

import hashlib
from collections.abc import Callable
from typing import Any

from kohakuterrarium.core.conversation.locator import TOOL_FEEDBACK_KIND
from kohakuterrarium.core.conversation.text_size import closer_tokens
from kohakuterrarium.core.tools.output_size import beginning, ending
from kohakuterrarium.core.tools.whole_output import shown_file
from kohakuterrarium.llm.message import FittedText, Message, TextPart
from kohakuterrarium.llm.room import room_of
from kohakuterrarium.modules.tool.base import MAX_LINE_CHARS, DefaultMaxOutput

# The least a text is cut to, however many there are in a message.
_LEAST_TOKENS = 200
# No text has more tokens than this for each character.
_MOST_TOKENS_A_CHAR = 3
FILE_NAME = "message.txt"


def longest_message(llm: Any) -> int:
    """The tokens a message to ``llm`` may have; 0 where nothing is made smaller."""
    room = room_of(llm)
    is_known = room.small or getattr(llm, "told_window", 0)
    return room.message if is_known else 0


def _texts(message: Message) -> list[tuple[int, str]]:
    """The texts of ``message`` with their places in its content."""
    if isinstance(message.content, str):
        return [(0, message.content)]
    parts = enumerate(message.content or ())
    return [(at, one.text) for at, one in parts if isinstance(one, TextPart)]


def may_be_long(message: Message, most: int) -> bool:
    """Whether ``message`` is one that could have more than ``most`` tokens of text."""
    if not most or message.role != "user":
        return False
    # The results of tools in a text format have their share already.
    if message.metadata.get("kind") == TOOL_FEEDBACK_KIND:
        return False
    chars = sum(len(text) for _, text in _texts(message))
    return chars * _MOST_TOKENS_A_CHAR > most


def fit(
    message: Message, llm: Any, keep: Callable[[str], str], unseen: dict[int, str]
) -> tuple[FittedText | None, int]:
    """What the model gets of the texts of ``message``, None for all of it (blocking).

    ``keep`` writes a text into a file and returns its path. ``unseen`` are the words
    for pictures there is no room for, by their place. Beside it stand the tokens of a
    text that is cut from now on, 0 for one that stays as it was.
    """
    most = longest_message(llm)
    texts = _texts(message) if may_be_long(message, most) else []
    made_of = repr((most, texts, unseen)).encode("utf-8", "replace")
    known = hashlib.sha256(made_of).hexdigest()
    if message.fitted is not None and message.fitted.known == known:
        return message.fitted, 0
    sizes = {at: closer_tokens(text) for at, text in texts}
    size = sum(sizes.values())
    cut = dict(unseen)
    if is_long := size > most:
        share = max(_LEAST_TOKENS, room_of(llm).attached // len(texts))
        long = ((at, text) for at, text in texts if sizes[at] > share)
        cut |= {at: ends(text, share, keep, "message") for at, text in long}
    return FittedText(known, cut) if cut else None, int(size) if is_long else 0


def ends(text: str, tokens: int, keep: Callable[[str], str], what: str) -> str:
    """The beginning and the end of ``text``, and between them where all of it is.

    ``what`` it is a text of: a message or a file.
    """
    lines = _in_lines(text)
    path, limit = keep(lines), DefaultMaxOutput.of_tokens(tokens)
    first = beginning(lines, limit // 2, limit)
    last = ending(lines[len(first) :], limit // 2, limit)
    left = len(lines) - len(first) - len(last)
    at = first.count("\n") + 1
    note = (
        f"[{left} of the {len(lines)} characters of this {what} are left out here, "
        "because your context has no room for them. All of it is in "
        f"{shown_file(path)}: read it in parts from line {at} on, or search it.]"
    )
    return f"{first}\n\n{note}\n\n{last}"


def _in_lines(text: str) -> str:
    """``text`` with its overlong lines broken, so that a tool can show all of it."""
    lines: list[str] = []
    for line in text.split("\n"):
        while len(line) > MAX_LINE_CHARS:
            end = line.rfind(" ", 1, MAX_LINE_CHARS) + 1 or MAX_LINE_CHARS
            lines.append(line[:end])
            line = line[end:]
        lines.append(line)
    return "\n".join(lines)


__all__ = ["FILE_NAME", "ends", "fit", "longest_message", "may_be_long"]
