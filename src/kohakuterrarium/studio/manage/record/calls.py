"""The messages of rooms in which the user called a manager, until it is known what
became of each.

An entry has the id of the ``message``, its ``room`` as ``kt_send`` takes it, the
``path`` of the session, the ``channel``, and as ``seq`` the number under which the
manager was given it. ``end`` is empty until then.
"""

from collections.abc import Callable, Sequence
from typing import Any

# So much of what was said before is given with a call.
BEFORE = 10
BEFORE_CHARS = 300
# So far back the message that the user answers is looked for.
LOOK_BACK = 200
KEPT = 30
ANSWERED = "answered"
# It has answered, and a machine that is away gets that later.
HELD = "held"
SILENT = "silent"
# The user stopped the turn that had read it.
STOPPED = "stopped"


class Calls:
    """The entries of one manager, in the list that its state saves."""

    def __init__(self, entries: list[dict[str, Any]]) -> None:
        self._entries = entries

    def has(self, message: str) -> bool:
        return any(one["message"] == message for one in self._entries)

    def add(self, letter: dict[str, Any]) -> None:
        """Remember a letter that is a call from a room."""
        kept = ("message", "path", "channel", "seq", "at")
        entry = {key: letter[key] for key in kept}
        self._entries.append({**entry, "room": letter["place"], "end": ""})
        del self._entries[:-KEPT]

    def open(self) -> list[dict[str, Any]]:
        return [one for one in self._entries if not one["end"]]

    def answered(
        self, room: str, held_for: Sequence[str], given: Callable[[int], bool]
    ) -> None:
        """The manager wrote in ``room``, which the machines ``held_for`` get later.

        ``given`` tells by its number whether it knew of a call then.
        """
        for one in self.open():
            if one["room"] == room and given(one["seq"]):
                one["end"] = HELD if held_for else ANSWERED
                one["machines"] = list(held_for)

    def told(self, now: Callable[[dict[str, Any]], dict[str, Any]]) -> list[dict]:
        """What the room says of each, all but the answered ones, as
        :meth:`~kohakuterrarium.studio.manage.letters.Reader.calls` has it.

        ``now`` gives the ``state`` of one without an end, and what belongs to it.
        """
        found = []
        for one in self._entries:
            if one["end"] == ANSWERED:
                continue
            state = {"state": one["end"], "machines": one.get("machines", [])}
            about = {key: one[key] for key in ("message", "channel", "path")}
            found.append(about | (state if one["end"] else now(one)))
        return found


__all__ = [
    "ANSWERED",
    "BEFORE",
    "BEFORE_CHARS",
    "HELD",
    "KEPT",
    "LOOK_BACK",
    "SILENT",
    "STOPPED",
    "Calls",
]
