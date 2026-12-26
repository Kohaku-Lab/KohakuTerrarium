"""One thing the palette can go to, and its row on screen."""

from dataclasses import dataclass

from kohakuterrarium.terminal.ktui.words import say

COMMAND = "command"
CHOSEN = "›"
# what of a name stays in a short row, before its kind goes (``label_min`` of the list)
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


def row(entry: Entry, value: str, chosen: bool = False) -> dict:
    """The entry as an item of a list: its name, what it is, the kind at the right end. The list
    cuts them to its width. ``chosen`` shows without colours too."""
    return {
        "label": entry.name,
        "detail": entry.about or None,
        "note": entry.said_kind or None,
        "icon": f"{CHOSEN if chosen else ' '} {entry.icon}",
        "tone": entry.tone or ("accent" if chosen else None),
        "value": value,
    }
