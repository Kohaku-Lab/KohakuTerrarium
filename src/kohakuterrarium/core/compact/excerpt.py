"""Shorten a long tool result to what a summary can use of it."""

import re
from collections import Counter

# A text is repetitive when most of its lines have only common words and few forms.
_MIN_LINES = 20
_USUAL_LINES = 0.8
_COMMON_WORD = 0.05
_FORMS, _FORMS_COVER = 3, 0.9
_END_PART = 3

_WORD_RE = re.compile(r"[^\W\d_]+")
_FORM_RE = re.compile(r"\w+")


def _unusual(lines: list[str]) -> list[int]:
    """The numbers of the lines that stand out; empty when no pattern is there."""
    if len(lines) < _MIN_LINES:
        return []
    words = [set(_WORD_RE.findall(line)) for line in lines]
    count = Counter(word for line in words for word in line)
    common = len(lines) * _COMMON_WORD
    found = [n for n, line in enumerate(words) if any(count[w] < common for w in line)]
    if len(found) > len(lines) * (1 - _USUAL_LINES):
        return []
    usual = set(range(len(lines))).difference(found)
    forms = Counter(_FORM_RE.sub("w", lines[n]).strip() for n in usual)
    covered = sum(number for _, number in forms.most_common(_FORMS))
    return found if covered >= len(usual) * _FORMS_COVER else []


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
