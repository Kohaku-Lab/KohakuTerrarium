"""Creatures of a session in a server whose machine is away."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

MARK = "–"
LATER = {
    "stop": "stops",
    "kill": "stops",
    "pause": "pauses",
    # with its whole session
    "stop_session": "stops",
    "end_session": "ends",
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
        return f"{LATER[self.held]} once it is back" if self.held else ""

    @property
    def brief(self) -> str:
        """Both on two short lines, for a narrow column."""
        then = f"then {LATER[self.held]}" if self.held else ""
        return f"away {self._left()}".rstrip() + f"\n{then}"

    @property
    def kept(self) -> str:
        """Up to when what is shown of it reaches, and why."""
        upto = f"as of {left}; " if (left := self._left()) else ""
        return f"{upto}{self.machine} is away"

    def _left(self) -> str:
        if not self.since:
            return ""
        left = datetime.fromtimestamp(self.since)
        today = left.date() == datetime.now().date()
        return f"{left:%H:%M}" if today else f"{left:%b %d %H:%M}"

    def __str__(self) -> str:
        return f"away since {self._left()}" if self.since else "away"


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
