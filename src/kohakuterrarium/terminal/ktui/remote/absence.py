"""Creatures of a session in a server that do not run now: their machine is away, or could
not bring them back."""

from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.studio.persistence.listed.reach import left_at
from kohakuterrarium.terminal.ktui.words import said_by_server, say
from kohakuterrarium.utils.wording.signs import signs_shown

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
    # why the machine, which is there, could not bring it back; empty: that is away
    failed: str = ""

    @property
    def why(self) -> str:
        """What there is to say when something is asked of it."""
        if self.is_unread:
            return say("did not come back")
        if self.failed:
            return say("did not come back on {machine}", machine=self.machine)
        return say("{machine} is away", machine=self.machine)

    @property
    def is_unread(self) -> bool:
        """Whether it is one of the server's own computer: nothing keeps a message for it."""
        return bool(self.failed) and self.machine == HOST_NODE

    @property
    def stop_waits(self) -> bool:
        return self.held not in ("", "pause")

    @property
    def later(self) -> str:
        return say(LATER[self.held]) if self.held else ""

    @property
    def brief(self) -> str:
        """Both on two short lines, for a narrow column."""
        if self.failed:
            return f"{say('did not come back')}\n"
        then = say(THEN[self.held]) if self.held else ""
        return (
            f"{say('away {left}', left=self._left()).rstrip()}\n{then}"
            if self.since
            else f"{say('away')}\n{then}"
        )

    @property
    def kept(self) -> str:
        """Up to when what is shown of it reaches, and why."""
        if not self.failed and (left := self._left()):
            return say(
                "as of {left}; {machine} is away", left=left, machine=self.machine
            )
        return self.why

    def input_hint(self, name: str) -> str:
        """What the empty input box says of a message to it."""
        if self.is_unread:
            return say("not reachable: it did not come back")
        return say("message {name} · {kept}", name=name, kept=self.kept)

    def _left(self) -> str:
        return left_at(self.since)

    def __str__(self) -> str:
        if self.failed:
            return say("did not come back")
        return (
            say("away since {left}", left=self._left()) if self.since else say("away")
        )


def absence_in(info: dict[str, Any]) -> Absence | None:
    """What a server's creature row says; None for one that is there."""
    if not is_missed(info):
        return None
    machine, held = str(info.get("home_node") or ""), str(info.get("held") or "")
    since, why = float(info.get("away_since") or 0), ""
    if "return_failed" in info:
        error = str((info["return_failed"] or {}).get("error") or "")
        why = said_by_server(error) if error else say("did not come back")
    return Absence(machine, since, held, why)


def is_missed(info: dict[str, Any]) -> bool:
    """Whether a server's creature row is of one that does not run now: its machine is
    away or could not bring it back."""
    return info.get("away_since") is not None or "return_failed" in info


def session_away(machines: list[dict[str, Any]], session_id: str) -> Absence | None:
    """The machine that has a session, of those a server says are away."""
    for one in machines:
        if session_id in (one.get("sessions") or ()):
            held = str((one.get("stopping") or {}).get(session_id) or "")
            return Absence(str(one["node_id"]), float(one.get("last_seen") or 0), held)
    return None


def machine_of(creature: Any) -> str:
    """The place at which only its tools work, with the folder there, and the other machine
    it runs on; empty for one that is wholly on the machine of its session."""
    home = getattr(creature, "home", HOST_NODE)
    said = [place_line(place_of(getattr(creature, "agent", None)))]
    return " · ".join(filter(None, [*said, "" if home == HOST_NODE else home]))


def place_of(agent: Any) -> dict[str, Any] | None:
    """Where the tools of a creature work when that is elsewhere, and how the line is."""
    if (hands := hands_of(agent)) is not None:
        return hands.to_dict()
    return getattr(agent, "works_at", None)


def place_line(place: dict[str, Any] | None) -> str:
    """``Station:/srv/bot``, and that there is no line to it."""
    if place is None:
        return ""
    at = signs_shown(f"{place['label']}:{place['folder']}")
    said = {"lost": say("no connection"), "again": say("connecting again")}
    return f"{at} ({said[place['state']]})" if place["state"] in said else at


def absence_of(creature: Any) -> Absence | None:
    return getattr(creature, "absence", None)
