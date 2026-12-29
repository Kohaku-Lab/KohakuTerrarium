"""Agents that want to come in: a number to compare, and an answer of the user.

Several can wait at a time. Only while the user expects one, after opening the address or
asking for the steps, does a waiting agent come forward by itself on the pages.
"""

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.api.remote_access.pairing.desk import Answer

EXPECT_SECONDS = 15 * 60
KNOCK_SECONDS = 10 * 60
# A crowd at the door pushes out whoever waited longest.
MAX_WAITING = 10


@dataclass
class Knock:
    """An agent whose user sees the number in a browser and waits."""

    id: str
    ticket: str
    number: str
    name: str
    # The site the browser goes back to, as the agent names it; only the number
    # tells that it is the one the user has just added.
    host: str
    expires_at: float
    # What the sign-in needs to go on.
    details: Any
    # The address it came to.
    at: str
    answer: Answer = "waiting"


class AgentDesk:
    """Everybody who waits now."""

    def __init__(
        self, changed: Callable[[], None], clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._changed = changed
        self._clock = clock
        self._knocks: dict[str, Knock] = {}
        self._expected_until = 0.0

    def expect(self) -> None:
        """The user is about to add an agent."""
        self._expected_until = self._clock() + EXPECT_SECONDS
        self._changed()

    def seconds_expected(self) -> int:
        return max(0, int(self._expected_until - self._clock()))

    def knock(self, name: str, host: str, details: Any, at: str) -> Knock:
        """Somebody wants in at the address ``at``; the ticket is for their browser."""
        self._forget_old()
        while len(self._knocks) >= MAX_WAITING:
            del self._knocks[next(iter(self._knocks))]
        knock = Knock(
            id=secrets.token_hex(8),
            ticket=secrets.token_urlsafe(32),
            number=f"{secrets.randbelow(10_000):04d}",
            name=name,
            host=host,
            expires_at=self._clock() + KNOCK_SECONDS,
            details=details,
            at=at,
        )
        self._knocks[knock.ticket] = knock
        self._changed()
        return knock

    def waiting(self) -> list[Knock]:
        """Those without an answer, the first one first."""
        self._forget_old()
        return [k for k in self._knocks.values() if k.answer == "waiting"]

    def answer(self, knock_id: str, allow: bool) -> bool:
        """Allow or refuse one; False when it no longer waits."""
        for knock in self.waiting():
            if knock.id == knock_id:
                knock.answer = "allowed" if allow else "refused"
                self._changed()
                return True
        return False

    def look(self, ticket: str) -> Knock | None:
        """The one behind a ticket; an answered one is handed out once."""
        self._forget_old()
        knock = self._knocks.get(ticket)
        if knock is not None and knock.answer != "waiting":
            del self._knocks[ticket]
            if knock.answer == "allowed":
                self._expected_until = 0.0
            self._changed()
        return knock

    def leave(self, at: str | None, last: bool) -> None:
        """The address ``at`` closes: who came to it waits no more. With the ``last``
        one nobody is expected either."""
        self._knocks = {t: k for t, k in self._knocks.items() if k.at != at}
        if last:
            self._expected_until = 0.0
        self._changed()

    def _forget_old(self) -> None:
        now = self._clock()
        self._knocks = {t: k for t, k in self._knocks.items() if k.expires_at > now}


__all__ = ["AgentDesk", "Knock"]
