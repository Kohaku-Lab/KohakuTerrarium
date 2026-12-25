"""What an edit says about a text that its file does not have: the place it may mean."""

import re
from collections import Counter
from difflib import SequenceMatcher

from kohakuterrarium.utils.file.text.encoding import shown

_SHOWN_LINES = 12
_SHOWN_CHARS = 300
_COMPARED_LINES = 20_000
_LIKE = 0.6
# Lines longer than this are compared by their beginning only.
_LONG_LINE = 500
_SAME_START = 20
# As ``read`` and other programs number the lines they show.
_LINE_NUMBER = re.compile(r"^[ \t]*\d+(?:\t|\u2192|: ?|\| ?)", re.MULTILINE)


def not_there(text: str, old: str, name: str = "old", of: str = "the file") -> str:
    """Why ``old`` was not found in ``text``, with the lines that come closest.

    ``name`` is how the caller calls it, ``of`` what the text is.
    """
    missing = f"{name} is not in {of}"
    for wrote, plain in (("\\\\", "\\"), ('\\"', '"'), ("\\n", "\n")):
        if wrote in old and old.replace(wrote, plain) in text:
            return (
                f"{missing}: it has more backslashes than the text there. "
                "Give the text as it stands."
            )
    plain = _LINE_NUMBER.sub("", old)
    if plain != old and plain.strip() and plain in text:
        return (
            f"{missing}: it has line numbers in front of its lines, which {of} has "
            "not. Give the lines without their numbers."
        )
    lines, wanted = text.split("\n"), old.strip("\n").split("\n")
    if max(map(len, wanted)) > _LONG_LINE:
        return missing + (_same_start(text, old) or ".")
    at = _closest(lines, wanted)
    if at is None:
        return missing + (_same_start(text, old) or ", nor a line like it.")
    place = lines[at : at + len(wanted)]
    same = [line.split() for line in place] == [line.split() for line in wanted]
    why = "with other spaces" if same else "the closest place"
    rows = numbered_lines(place[:_SHOWN_LINES], at + 1)
    return f"{missing}; {why}, as it stands there:\n{rows}"


def numbered_lines(lines: list[str], first: int) -> str:
    """``lines`` as ``read`` shows them, long ones cut."""
    return "\n".join(
        f"{number}\t{shown(cut(line, _SHOWN_CHARS))}"
        for number, line in enumerate(lines, start=first)
    )


def cut(line: str, most: int) -> str:
    """``line``, or its beginning and how long it is."""
    if len(line) <= most:
        return line
    return f"{line[:most]} ... ({len(line)} characters)"


def lines_with(text: str, old: str) -> str:
    """The numbers of the lines where ``old`` begins."""
    found: list[str] = []
    at = text.find(old)
    while at >= 0 and len(found) < _SHOWN_LINES:
        found.append(str(text.count("\n", 0, at) + 1))
        at = text.find(old, at + len(old))
    return ", ".join([*found, "..."] if at >= 0 else found)


def _closest(lines: list[str], wanted: list[str]) -> int | None:
    """The index where ``wanted`` most likely stands, by its lines or one like them."""
    places: dict[str, list[int]] = {}
    for index, line in enumerate(lines):
        places.setdefault(" ".join(line.split()), []).append(index)
    votes: Counter[int] = Counter()
    for offset, line in enumerate(wanted):
        plain = " ".join(line.split())
        here = places.get(plain, []) if len(plain) > 2 else []
        if len(here) <= _SHOWN_LINES:
            votes.update(index - offset for index in here if index >= offset)
    if votes:
        return votes.most_common(1)[0][0]
    offset, longest = max(enumerate(wanted), key=lambda one: len(one[1].strip()))
    matcher = SequenceMatcher(None, "", longest.strip(), autojunk=False)
    best, likeness = None, _LIKE
    for index, line in enumerate(lines[:_COMPARED_LINES]):
        matcher.set_seq1(line.strip()[:_LONG_LINE])
        if matcher.real_quick_ratio() <= likeness or matcher.quick_ratio() <= likeness:
            continue
        if (ratio := matcher.ratio()) > likeness:
            best, likeness = max(index - offset, 0), ratio
    return best


def _same_start(text: str, old: str) -> str:
    """Where the file has the beginning of ``old``, and how it goes on there."""
    low, high = 0, len(old)
    while low < high:
        middle = (low + high + 1) // 2
        low, high = (middle, high) if old[:middle] in text else (low, middle - 1)
    if low < _SAME_START:
        return ""
    at = text.find(old[:low])
    line = text.count("\n", 0, at) + 1
    there, here = text[at + low : at + low + 80], old[low : low + 80]
    return (
        f"; its first {low} characters are at line {line}. "
        f"There it goes on with:\n{shown(there)}\ninstead of:\n{here}"
    )


__all__ = ["cut", "lines_with", "not_there", "numbered_lines"]
