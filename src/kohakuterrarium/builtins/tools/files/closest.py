"""What a file holds instead of a text that an edit did not find in it."""

import re
from difflib import SequenceMatcher

# Written differently by models and files that mean the same text.
_LOOSE = re.compile(r"\\+[nrt]|\\|\s")
_SPACE = re.compile(r"\s")
_MAX_LINES = 20
_MAX_CHARS = 1500
# Beyond this many lines only a text that differs in _LOOSE characters is looked for.
_MAX_COMPARED = 20_000
_ALIKE = 0.6
_LINE_CHARS = 400


def instead_of(content: str, old: str, new: str = "") -> str:
    """The place in ``content`` that ``old`` may mean, or that ``new`` is there."""
    if place := _loosely(content, old):
        first, last = place
        found = "\n".join(content.split("\n")[first : last + 1])
        what = (
            "spaces and line breaks"
            if _SPACE.sub("", old) in _SPACE.sub("", found)
            else "backslashes"
        )
        return _shown(content, first, last, f"differs from old only in {what}")
    if new.strip() and new in content:
        line = content.count("\n", 0, content.index(new)) + 1
        return f"new is already there, at line {line}."
    if place := _alike(content, old):
        return _shown(content, *place, "is the closest to old")
    return "Nothing in the file is close to it: read the file again."


def _loosely(content: str, old: str) -> tuple[int, int] | None:
    """First and last line of ``old`` when only _LOOSE characters differ."""
    wanted = _LOOSE.sub("", old)
    if not wanted:
        return None
    kept, places, at = [], [], 0
    for loose in _LOOSE.finditer(content):
        kept.append(content[at : loose.start()])
        places.append((at, loose.start()))
        at = loose.end()
    kept.append(content[at:])
    places.append((at, len(content)))
    start = "".join(kept).find(wanted)
    if start < 0:
        return None
    first = _origin(places, start)
    last = _origin(places, start + len(wanted) - 1)
    return content.count("\n", 0, first), content.count("\n", 0, last)


def _origin(places: list[tuple[int, int]], index: int) -> int:
    """Where the character ``index`` of the joined ``places`` stands in the file."""
    for start, end in places:
        if index < end - start:
            return start + index
        index -= end - start
    return places[-1][1]


def _alike(content: str, old: str) -> tuple[int, int] | None:
    """The lines around the one most like the longest line of ``old``."""
    lines, wanted = content.split("\n"), old.strip("\n").split("\n")
    longest = max(range(len(wanted)), key=lambda i: len(wanted[i].strip()))
    if len(lines) > _MAX_COMPARED or not wanted[longest].strip():
        return None
    matcher = SequenceMatcher(b=wanted[longest].strip()[:_LINE_CHARS], autojunk=False)
    best, place = _ALIKE, None
    for number, line in enumerate(lines):
        matcher.set_seq1(line.strip()[:_LINE_CHARS])
        if matcher.real_quick_ratio() > best and matcher.quick_ratio() > best:
            if (ratio := matcher.ratio()) > best:
                best, place = ratio, number
    if place is None:
        return None
    first = max(0, place - longest)
    return first, min(len(lines) - 1, first + len(wanted) - 1)


def _shown(content: str, first: int, last: int, what: str) -> str:
    lines = content.split("\n")[first : last + 1]
    text = "\n".join(lines[:_MAX_LINES])[:_MAX_CHARS]
    where = f"line {first + 1}" if first == last else f"lines {first + 1}-{last + 1}"
    return f"The file at {where} {what}:\n{text}"


__all__ = ["instead_of"]
