"""The lines of the files a question shows: where a remark stands, and what is new in them.

A place is written as on the web page: ``name:12`` and the line itself.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

_DIFFS = {".diff", ".patch"}
_HEAD = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
# Both sides of a rename stand in the line; the file is the new one.
_FILE = re.compile(r"diff --git .*? b/(.+)")
_OF_LINE = 120


@dataclass(frozen=True)
class Line:
    """One line of a shown file; ``file`` is the one a patch changes."""

    text: str
    number: int
    file: str = ""

    def place(self, name: str) -> str:
        """Its address with its words, the same for the user and for who reads it."""
        where = " ".join(dict.fromkeys(part for part in (name, self.file) if part))
        said = self.text.strip()[:_OF_LINE]
        return f"{where}:{self.number}" + (f" `{said}`" if said else "")


@dataclass
class _Hunk:
    file: str
    head: str
    lines: list[Line] = field(default_factory=list)

    @property
    def changes(self) -> set[tuple[str, str]]:
        return {(self.file, one.text) for one in self.lines if one.text[:1] in "+-"}


def is_patch(name: str) -> bool:
    return Path(name).suffix.lower() in _DIFFS


def lines_of(name: str, text: str) -> list[Line]:
    """The lines one can say something to; of a patch those of its hunks."""
    if is_patch(name):
        return [line for hunk in _hunks(text) for line in hunk.lines]
    return [Line(row, number) for number, row in enumerate(text.splitlines(), 1)]


def files_of(patch: str) -> list[str]:
    """The files a patch changes, those without lines to show included."""
    return list(dict.fromkeys(_read(patch)[1]))


def new_in_patch(before: str, now: str) -> str:
    """The hunks of ``now`` with a changed line that the patch ``before`` has not."""
    known = {change for hunk in _hunks(before) for change in hunk.changes}
    fresh = [hunk for hunk in _hunks(now) if hunk.changes - known]
    return "\n".join(
        row for hunk in fresh for row in (hunk.head, *(one.text for one in hunk.lines))
    )


def _hunks(text: str) -> list[_Hunk]:
    return _read(text)[0]


def _read(text: str) -> tuple[list[_Hunk], list[str]]:
    """The hunks of a patch, and the files its heads name."""
    found: list[_Hunk] = []
    files: list[str] = []
    file = before = ""
    old = new = old_left = new_left = 0
    for row in text.splitlines():
        if (old_left > 0 or new_left > 0) and not row.startswith("\\"):
            sign = row[:1]
            found[-1].lines.append(Line(row or " ", old if sign == "-" else new, file))
            if sign != "+":
                old, old_left = old + 1, old_left - 1
            if sign != "-":
                new, new_left = new + 1, new_left - 1
        elif head := _HEAD.match(row):
            old, new = int(head[1]), int(head[3])
            old_left, new_left = (int(n) if n else 1 for n in (head[2], head[4]))
            found.append(_Hunk(file, row))
        elif named := _FILE.fullmatch(row):
            files.append(named[1])
        elif row.startswith("--- "):
            before = _named(row)
        elif row.startswith("+++ "):
            file = _named(row) or before
            files.append(file)
    return found, files


def _named(row: str) -> str:
    name = re.sub(r"^[ab]/", "", row[4:].split("\t")[0].strip())
    return "" if name == "/dev/null" else name


__all__ = ["Line", "files_of", "is_patch", "lines_of", "new_in_patch"]
