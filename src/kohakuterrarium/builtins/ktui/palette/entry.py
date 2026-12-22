"""One thing the palette can go to, and its row on screen."""

from dataclasses import dataclass

from rich.cells import cell_len, set_cell_size

COMMAND = "command"
# cells before a row's name: KohakuTUI's fold mark, the chosen row's mark, the entry's
MARKS = 6
CHOSEN = "›"
GAP = 2


@dataclass(frozen=True)
class Entry:
    """``action`` is what choosing it does, ``<what>:<which>``; ``kind`` is the word at the
    right end of its row; ``words`` find it too without being shown."""

    name: str
    about: str = ""
    kind: str = ""
    action: str = ""
    icon: str = " "
    tone: str | None = None
    words: str = ""


def row(entry: Entry, value: str, width: int, chosen: bool = False) -> dict:
    """The entry as a list item filling ``width`` cells: the name, what it is (cut first when
    room is short), the kind at the right end. ``chosen`` shows without colours too."""
    room = width - MARKS - cell_len(entry.name) - GAP
    kind = entry.kind if cell_len(entry.kind) + GAP <= room else ""
    about = _cut(entry.about, room - (cell_len(kind) + GAP if kind else 0))
    detail = about
    if kind:
        detail = set_cell_size(about, room - cell_len(kind)) + kind
    return {
        "label": entry.name,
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
