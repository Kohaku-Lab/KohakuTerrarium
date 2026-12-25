"""What stands between the messages of a channel: the day, what is new, who came and went."""

from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any

from kohakutui.ui import Cell, Text

from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.terrarium.graph.topology import Attendance

HUMAN = "human"


def by_user(row: dict[str, Any]) -> bool:
    """Whether the user wrote it: only creatures have a sender id."""
    return row.get("sender") == HUMAN and not row.get("sender_id")


def called(row: dict[str, Any]) -> str:
    """Who wrote a message, or the one a ``quote`` tells of."""
    return say("you") if by_user(row) else str(row.get("sender") or "")


def day_of(day: date) -> str:
    today = date.today()
    if day == today:
        return say("today")
    return say("yesterday") if day == today - timedelta(days=1) else day.isoformat()


def day_line(day: date) -> Cell:
    return _line(f"── {day_of(day)} ──", "faint")


def new_line() -> Cell:
    return _line(f"── {say('new messages')} ──", "accent")


def came_and_went(
    lines: Iterable[Attendance], after: float, until: float
) -> Cell | None:
    """Who joined and left later than ``after`` up to ``until``; what was undone in
    between is left out."""
    changes: dict[str, list[Attendance]] = {}
    for line in lines:
        if after < line.ts <= until:
            changes.setdefault(line.creature_id, []).append(line)
    lasting = [c[-1] for c in changes.values() if c[0].joined == c[-1].joined]
    said = [
        say(sentence, names=", ".join(names))
        for joined, sentence in ((False, "{names} left"), (True, "{names} joined"))
        if (names := [line.name for line in lasting if line.joined == joined])
    ]
    return _line(" · ".join(said), "faint") if said else None


def _line(text: str, tone: str) -> Cell:
    return Cell(role="system", icon="", children=[Text(text, tone=tone)])


__all__ = ["by_user", "called", "came_and_went", "day_line", "day_of", "new_line"]
