"""One line of a Settings section: what it says, and what can be done with it."""

from dataclasses import dataclass

from rich.cells import cell_len, set_cell_size

from kohakuterrarium.builtins.ktui.palette.entry import CHOSEN
from kohakuterrarium.builtins.ktui.words import say

SWITCH = {True: "[✓]", False: "[ ]"}
CURRENT = " ● "
PLAIN = "   "
# cells before a label: KohakuTUI's fold mark, the chosen row's mark, the switch
MARKS = 8
LABEL_MAX = 42
# each language in its own words
LANGUAGE_NAMES = {
    "en": "English",
    "zh-TW": "繁體中文",
    "zh-CN": "简体中文",
    "ja": "日本語",
    "ko": "한국어",
    "de": "Deutsch",
}


@dataclass(frozen=True)
class Choice:
    """A setting ←/→ steps through. ``shown`` is what stands for its value, when another
    word does."""

    name: str
    options: tuple[str, ...]
    value: str
    shown: str = ""

    def step(self, by: int) -> str:
        at = self.options.index(self.value) if self.value in self.options else 0
        return self.options[(at + by) % len(self.options)]


@dataclass(frozen=True)
class Row:
    """``action`` is what enter does and ``enter`` its word on the key line. ``on`` makes it a
    switch, ``choice`` a value to step through. A ``head`` is a heading."""

    label: str
    detail: str = ""
    action: str = ""
    enter: str = ""
    on: bool | None = None
    choice: Choice | None = None
    current: bool = False
    head: bool = False
    faint: bool = False

    @property
    def key(self) -> str:
        """Its name within the section."""
        return self.action or (self.choice.name if self.choice else self.label)

    @property
    def text(self) -> str:
        """All it says after its label."""
        shown = f"‹ {self.choice.shown or self.choice.value} ›" if self.choice else ""
        return "  ".join(p for p in (shown, self.detail) if p)


def option_name(setting: str, option: str) -> str:
    """What is shown for an option of a display setting."""
    if setting == "theme" and option != "auto":
        return option
    return LANGUAGE_NAMES.get(option) or say(option)


def label_cells(rows: list[Row], width: int) -> int:
    """The cells every label of ``rows`` gets in a row of ``width``."""
    widths = [cell_len(r.label) for r in rows if not r.head]
    return min(max(widths, default=0), LABEL_MAX, (width - MARKS) // 2)


def item(row: Row, label: int, width: int, chosen: bool) -> dict:
    """The row as a list item of ``width`` cells, its label ``label`` cells wide."""
    if row.head:
        return {"label": row.label, "value": f"head:{row.label}", "tone": "faint"}
    mark = SWITCH[row.on] if row.on is not None else CURRENT if row.current else PLAIN
    name = row.label
    if cell_len(name) > label:
        name = set_cell_size(name, label - 1) + "…"
    room = width - MARKS - label - 2
    text = row.text
    if cell_len(text) > room:
        text = set_cell_size(text, max(0, room - 1)).rstrip() + "…"
    tone = "success" if row.current else "faint" if row.faint else None
    if row.on is False:
        tone = "muted"
    return {
        "label": set_cell_size(name, label) if text else name,
        "detail": text or None,
        "icon": f"{CHOSEN if chosen else ' '} {mark}",
        "tone": None if chosen else tone,
        "value": row.key,
    }


def whole(row: Row, label: int, width: int) -> str:
    """All the row says when :func:`item` leaves some of it out, else nothing."""
    cut = cell_len(row.label) > label or cell_len(row.text) > width - MARKS - label - 2
    return f"{row.label}: {row.text}" if cut else ""
