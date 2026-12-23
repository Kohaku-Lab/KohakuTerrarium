"""Shorten a long tool result to what a summary can use of it."""

import re
from collections import Counter

# A text is repetitive when so many of its lines have only common words.
_MIN_LINES = 20
_USUAL_LINES = 0.8
_COMMON_WORD = 0.05
_END_PART = 3

_WORD_RE = re.compile(r"[^\W\d_]+")


def _unusual(lines: list[str]) -> list[int]:
    """The numbers of the lines that stand out; empty when no pattern is there."""
    if len(lines) < _MIN_LINES:
        return []
    words = [set(_WORD_RE.findall(line)) for line in lines]
    count = Counter(word for line in words for word in line)
    common = len(lines) * _COMMON_WORD
    found = [n for n, line in enumerate(words) if any(count[w] < common for w in line)]
    return found if len(found) <= len(lines) * (1 - _USUAL_LINES) else []


def excerpt(text: str, limit: int) -> str:
    """``text`` in about ``limit`` characters.

    A repetitive text, such as a log, shows its first line and the lines that differ
    from the rest, in up to twice the room; any other its beginning and its end.
    """
    if len(text) <= limit:
        return text
    lines = text.splitlines()
    if unusual := _unusual(lines):
        kept, room = [lines[0][:limit]], 2 * limit
        for number in unusual:
            line = lines[number][:limit]
            if number and len(line) < room:
                kept.append(line)
                room -= len(line) + 1
        kept.append(
            f"... (the lines that differ from the rest; {len(lines)} lines, "
            f"{len(text)} chars total)"
        )
        return "\n".join(kept)
    end = limit // _END_PART
    return f"{text[: limit - end]}\n[...]\n{text[-end:]}\n... ({len(text)} chars total)"
