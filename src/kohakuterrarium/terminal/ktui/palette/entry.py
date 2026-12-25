"""One thing the palette can go to, and its row on screen."""

from dataclasses import dataclass

from rich.cells import cell_len, set_cell_size

from kohakuterrarium.terminal.ktui.words import say

COMMAND = "command"
# cells before a row's name: KohakuTUI's fold mark, the chosen row's mark, the entry's
MARKS = 6
CHOSEN = "›"
GAP = 2
# a long name is cut before the kind goes
MIN_NAME = 24


@dataclass(frozen=True)
class Entry:
    """``action`` is what choosing it does, ``<what>:<which>``; ``kind`` is the word at the
    right end of its row (``COMMAND`` for a command); ``words`` find it too without being shown,
    and one that is ``apart`` is listed only when it is found.
    """

    name: str
    about: str = ""
    kind: str = ""
    action: str = ""
    icon: str = " "
    tone: str | None = None
    words: str = ""
    apart: bool = False

    @property
    def said_kind(self) -> str:
        return say(COMMAND) if self.kind == COMMAND else self.kind


def row(
    entry: Entry, value: str, width: int, chosen: bool = False, least: int = MIN_NAME
) -> dict:
    """The entry as a list item filling ``width`` cells: the name (at least ``least`` of it),
    what it is (cut first when room is short), the kind at the right end. ``chosen`` shows
    without colours too."""
    word = entry.said_kind
    name = _cut(entry.name, max(least, width - MARKS - cell_len(word) - GAP))
    room = width - MARKS - cell_len(name) - GAP
    kind = word if cell_len(word) <= room else ""
    about = _cut(entry.about, room - (cell_len(kind) + GAP if kind else 0))
    detail = about
    if kind:
        detail = set_cell_size(about, room - cell_len(kind)) + kind
    return {
        "label": name,
        "detail": detail or None,
        "icon": f"{CHOSEN if chosen else ' '} {entry.icon}",
        "tone": entry.tone or ("accent" if chosen else None),
        "value": value,
    }


def _cut(text: str, cells: int) -> str:
    if cells < 4:
        return ""
    if cell_len(text) <= cells:
        return text
    return set_cell_size(text, cells - 1).rstrip() + "…"
