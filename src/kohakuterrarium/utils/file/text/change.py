"""What a tool changed in a text file, kept as lines, and how to take it back.

A change is ``{"id", "path"}`` with one of

- ``hunks``: ``[{"at", "old", "new", "above", "below"}]``, whole lines before and after,
  the line of the new text they start at, and up to three unchanged lines around them;
- ``made``: ``{"lines", "digest"}`` of a file that was not there before;
- ``lost``: ``"size"`` or ``"text"``, why nothing is kept.
"""

import hashlib
import uuid
from collections.abc import Iterable
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.file.text.encoding import has_other_bytes

MAX_KEPT_BYTES = 256 * 1024
# Texts with more changed lines than this are kept as one hunk.
_MAX_COMPARED = 4000
_AROUND = 3
# Changes with no more unchanged lines than this between them are one place.
_JOINED = 1


def split_lines(text: str) -> list[str]:
    """The lines of ``text``, each with its ``\\n``; only that ends a line."""
    parts = text.split("\n")
    lines = [part + "\n" for part in parts[:-1]]
    return [*lines, parts[-1]] if parts[-1] else lines


def _plain(text: str) -> str:
    return text.replace("\r\n", "\n")


def text_digest(text: str) -> str:
    """Equal for texts that differ in their line endings only."""
    return hashlib.sha256(_plain(text).encode("utf-8", "surrogatepass")).hexdigest()


def text_change(path: str | Path, before: str | None, after: str) -> dict[str, Any]:
    """The change of ``path`` from ``before`` to ``after``; None means no file."""
    if has_other_bytes((before or "") + after):
        return lost_change(path, "text")
    change: dict[str, Any] = {"id": uuid.uuid4().hex[:12], "path": str(path)}
    if before is None:
        lines = len(split_lines(after))
        return {**change, "made": {"lines": lines, "digest": text_digest(after)}}
    old, new = split_lines(_plain(before)), split_lines(_plain(after))
    hunks = [_hunk(old, new, *place) for place in _places(old, new)]
    kept = sum(
        len(part.encode("utf-8", "replace")) for h in hunks for part in _texts(h)
    )
    return {
        **change,
        **({"lost": "size"} if kept > MAX_KEPT_BYTES else {"hunks": hunks}),
    }


def lost_change(path: str | Path, reason: str) -> dict[str, Any]:
    """The change of ``path`` of which nothing can be kept."""
    return {"id": uuid.uuid4().hex[:12], "path": str(path), "lost": reason}


def _texts(hunk: dict[str, Any]) -> tuple[str, ...]:
    return hunk["old"], hunk["new"], hunk["above"], hunk["below"]


def _hunk(
    old: list[str], new: list[str], a: int, b: int, c: int, d: int
) -> dict[str, Any]:
    return {
        "at": c + 1,
        "old": "".join(old[a:b]),
        "new": "".join(new[c:d]),
        "above": "".join(new[max(0, c - _AROUND) : c]),
        "below": "".join(new[d : d + _AROUND]),
    }


def _places(old: list[str], new: list[str]) -> list[tuple[int, int, int, int]]:
    """Where the lines differ: from and to in ``old``, from and to in ``new``."""
    head = 0
    while head < min(len(old), len(new)) and old[head] == new[head]:
        head += 1
    tail = 0
    while tail < min(len(old), len(new)) - head and old[-1 - tail] == new[-1 - tail]:
        tail += 1
    left, right = old[head : len(old) - tail], new[head : len(new) - tail]
    if not left and not right:
        return []
    if max(len(left), len(right)) > _MAX_COMPARED:
        return [(head, len(old) - tail, head, len(new) - tail)]
    places: list[tuple[int, int, int, int]] = []
    for tag, a, b, c, d in SequenceMatcher(None, left, right).get_opcodes():
        if tag == "equal":
            continue
        if places and a + head - places[-1][1] <= _JOINED:
            places[-1] = (places[-1][0], b + head, places[-1][2], d + head)
        else:
            places.append((a + head, b + head, c + head, d + head))
    return places


class CannotTakeBack(Exception):
    """``reason``: ``changed``, ``unclear``, ``missing``, ``exists`` or ``lost``."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def hunk_count(change: dict[str, Any]) -> int:
    """How many places of ``change`` can be taken back one by one."""
    return 0 if "lost" in change else 1 if "made" in change else len(change["hunks"])


def take_back(
    text: str | None, change: dict[str, Any], number: int, *, again: bool = False
) -> str | None:
    """``text`` as it was before place ``number`` of ``change``; None means no file.

    ``again`` makes the change once more instead; a file made anew then needs its
    ``made["text"]``. Everything else in the text stays, down to its line endings.
    """
    if "lost" in change:
        raise CannotTakeBack("lost")
    if (made := change.get("made")) is not None:
        return _make_again(text, made) if again else _unmake(text, made)
    if text is None:
        raise CannotTakeBack("missing")
    hunk = change["hunks"][number]
    now, then = (hunk["old"], hunk["new"]) if again else (hunk["new"], hunk["old"])
    lines = split_lines(text)
    here, count = _find(lines, hunk, now)
    return "".join(_with_lines(lines, here, count, split_lines(then)))


def _unmake(text: str | None, made: dict[str, Any]) -> None:
    if text is None:
        raise CannotTakeBack("missing")
    if text_digest(text) != made.get("digest"):
        raise CannotTakeBack("changed")


def _make_again(text: str | None, made: dict[str, Any]) -> str:
    if text is not None:
        raise CannotTakeBack("exists")
    again = made.get("text")
    if not isinstance(again, str) or text_digest(again) != made.get("digest"):
        raise CannotTakeBack("lost")
    return again


def _with_lines(lines: list[str], at: int, count: int, put: list[str]) -> list[str]:
    """``lines`` with ``count`` of them replaced, in the file's own line ending."""
    ending = "\r\n" if any(line.endswith("\r\n") for line in lines) else "\n"
    above, below = lines[:at], lines[at + count :]
    bare = [line.rstrip("\n") for line in put]
    ends = [ending] * len(put)
    if put and not below and not put[-1].endswith("\n"):
        ends[-1] = ""
    if put and above and not above[-1].endswith("\n"):
        above[-1] += ending
    return [*above, *(b + e for b, e in zip(bare, ends, strict=True)), *below]


def _bare(lines: Iterable[str]) -> list[str]:
    return [line.rstrip("\r\n") for line in lines]


def _same_run(one: Iterable[str], other: Iterable[str]) -> int:
    count = 0
    for a, b in zip(one, other, strict=False):
        if a != b:
            break
        count += 1
    return count


def _find(lines: list[str], hunk: dict[str, Any], now: str) -> tuple[int, int]:
    """Where the lines ``now`` of ``hunk`` stand, and how many they are.

    What stands around them tells equal lines apart. Short lines need more of it,
    and a place where lines are gone needs it on both sides.
    """
    text = _bare(lines)
    want = _bare(split_lines(now))
    above, below = (_bare(split_lines(hunk[side])) for side in ("above", "below"))
    size, best, places = len(want), -1, []
    telling = sum(1 for line in want if line.strip()) >= _AROUND
    most = max(len(above), 1) + max(len(below), 1)
    for at in range(len(text) - size + 1):
        if size and text[at] != want[0] or text[at : at + size] != want:
            continue
        up = _same_run(reversed(above), reversed(text[max(0, at - _AROUND) : at]))
        down = _same_run(below, text[at + size : at + size + _AROUND])
        # The edge of the file counts as a line that is still the same.
        up += not above and at == 0
        down += not below and at + size == len(text)
        score = up + down
        if not telling and score < min(most, _AROUND):
            continue
        if not size and not (up and down):
            continue
        if score > best:
            best, places = score, [at]
        elif score == best:
            places.append(at)
    if not places:
        raise CannotTakeBack("changed")
    if len(places) > 1 and hunk["at"] - 1 not in places:
        raise CannotTakeBack("unclear")
    return (places[0] if len(places) == 1 else hunk["at"] - 1), size


__all__ = [
    "MAX_KEPT_BYTES",
    "CannotTakeBack",
    "hunk_count",
    "lost_change",
    "split_lines",
    "take_back",
    "text_change",
    "text_digest",
]
