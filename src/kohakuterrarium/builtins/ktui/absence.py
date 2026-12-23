"""Creatures of a session in a server whose machine is away."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from kohakuterrarium.builtins.ktui.words import say

MARK = "–"
LATER = {
    "stop": "stops once it is back",
    "kill": "stops once it is back",
    "pause": "pauses once it is back",
    # with its whole session
    "stop_session": "stops once it is back",
    "end_session": "ends once it is back",
}
THEN = {
    "stop": "then stops",
    "kill": "then stops",
    "pause": "then pauses",
    "stop_session": "then stops",
    "end_session": "then ends",
}


@dataclass(frozen=True)
class Absence:
    machine: str
    # when it left, in seconds since the epoch; 0 when that is not known
    since: float
    # what the machine does to the creature once it is back; empty for nothing
    held: str

    @property
    def stop_waits(self) -> bool:
        return self.held not in ("", "pause")

    @property
    def later(self) -> str:
        return say(LATER[self.held]) if self.held else ""

    @property
    def brief(self) -> str:
        """Both on two short lines, for a narrow column."""
        then = say(THEN[self.held]) if self.held else ""
        return (
            f"{say('away {left}', left=self._left()).rstrip()}\n{then}"
            if self.since
            else f"{say('away')}\n{then}"
        )

    @property
    def kept(self) -> str:
        """Up to when what is shown of it reaches, and why."""
        if left := self._left():
            return say(
                "as of {left}; {machine} is away", left=left, machine=self.machine
            )
        return say("{machine} is away", machine=self.machine)

    def _left(self) -> str:
        if not self.since:
            return ""
        left = datetime.fromtimestamp(self.since)
        today = left.date() == datetime.now().date()
        return f"{left:%H:%M}" if today else f"{left:%m-%d %H:%M}"

    def __str__(self) -> str:
        return (
            say("away since {left}", left=self._left()) if self.since else say("away")
        )


def absence_in(info: dict[str, Any]) -> Absence | None:
    """What a server's creature row says; None for one that is there."""
    if info.get("away_since") is None:
        return None
    machine, held = str(info.get("home_node") or ""), str(info.get("held") or "")
    return Absence(machine, float(info["away_since"]), held)


def session_away(machines: list[dict[str, Any]], session_id: str) -> Absence | None:
    """The machine that has a session, of those a server says are away."""
    for one in machines:
        if session_id in (one.get("sessions") or ()):
            held = str((one.get("stopping") or {}).get(session_id) or "")
            return Absence(str(one["node_id"]), float(one.get("last_seen") or 0), held)
    return None


def absence_of(creature: Any) -> Absence | None:
    return getattr(creature, "absence", None)
