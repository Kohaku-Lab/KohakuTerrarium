"""Which creature works in a place that exists once for the whole computer."""

import time
from collections.abc import Callable
from dataclasses import dataclass

from kohakuterrarium.computer.errors import PlaceBusyError

# A creature that has not used the place for this long no longer keeps it.
KEPT_S = 300.0


@dataclass
class Hold:
    creature: str
    session: str
    since: float
    last_used: float
    at_work: bool = False


class Holds:
    """One holder per place; others are told who it is and since when."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._holds: dict[str, Hold] = {}

    def take(self, place: str, creature: str, session: str) -> None:
        """Take or keep ``place`` for one call, which ends with :meth:`rest`.

        Raises ``PlaceBusyError`` while another creature uses it.
        """
        now = self._clock()
        hold = self._holds.get(place)
        if hold is not None and (hold.creature, hold.session) != (creature, session):
            unused = now - hold.last_used
            if hold.at_work or unused < KEPT_S:
                last = (
                    "and at work now" if hold.at_work else f"last {_span(unused)} ago"
                )
                raise PlaceBusyError(
                    f"{place} is in use by {hold.creature} for "
                    f"{_span(now - hold.since)}, {last}; there is only one. It is "
                    f"free once {hold.creature} stops or has not used it for "
                    f"{_span(KEPT_S)}"
                )
            hold = None
        if hold is None:
            hold = self._holds[place] = Hold(creature, session, now, now)
        hold.at_work = True

    def rest(self, place: str, creature: str, session: str) -> None:
        """The call is over; from now on the place counts as not used."""
        hold = self._holds.get(place)
        if hold is not None and (hold.creature, hold.session) == (creature, session):
            hold.at_work = False
            hold.last_used = self._clock()

    def release(self, place: str, creature: str, session: str) -> None:
        hold = self._holds.get(place)
        if hold is not None and (hold.creature, hold.session) == (creature, session):
            del self._holds[place]


def _span(seconds: float) -> str:
    return f"{seconds:.0f} s" if seconds < 90 else f"{seconds / 60:.0f} min"


# All creatures of this process share the computer.
HOLDS = Holds()
