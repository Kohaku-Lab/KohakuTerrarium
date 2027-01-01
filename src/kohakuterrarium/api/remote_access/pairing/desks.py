"""Who is let in at the addresses: the desk of whoever runs this KT, and one per account.

A person with an account brings a phone of their own in without the code, the question or
the list of anybody else. The phone proves nothing but itself: it still has to log in.
"""

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass

from kohakuterrarium.api.remote_access.pairing.desk import PairingDesk, PairingRequest
from kohakuterrarium.api.remote_access.pairing.devices import hash_of

TICKET_SECONDS = 5 * 60


@dataclass(frozen=True)
class _Ticket:
    device_id: str
    at: str
    expires_at: float


class Tickets:
    """Tickets with which a paired device goes to another address of the same KT.

    It fetches one where it is known, and the other address gives it a secret of its own
    for it. Nobody is asked: it is the same device, which may let others in. Each is good
    once and at one address.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._tickets: dict[str, _Ticket] = {}

    def new(self, device_id: str, at: str) -> str:
        """A ticket for the address ``at``; it replaces the device's last one for it."""
        now = self._clock()
        self._tickets = {
            value: one
            for value, one in self._tickets.items()
            if one.expires_at > now and (one.device_id, one.at) != (device_id, at)
        }
        value = secrets.token_urlsafe(32)
        self._tickets[value] = _Ticket(device_id, at, now + TICKET_SECONDS)
        return value

    def keys(self, device_id: str, at: str) -> list[str]:
        """The hashes of the tickets that a device can bring to ``at`` now."""
        return [
            hash_of(value)
            for value, one in self._tickets.items()
            if (one.device_id, one.at) == (device_id, at)
            and one.expires_at > self._clock()
        ]

    def use(self, value: str, at: str) -> str | None:
        """The device whose ticket this is; None when it is not good at ``at``."""
        ticket = self._tickets.get(value)
        if ticket is None or ticket.at != at or ticket.expires_at <= self._clock():
            return None
        del self._tickets[value]
        return ticket.device_id


class PairingDesks:
    """What the entrance asks about codes and tickets, whoever they are of."""

    def __init__(self, changed: Callable[[], None]) -> None:
        self._changed = changed
        self.main = PairingDesk(changed)
        self._own: dict[str, PairingDesk] = {}
        # Of devices that are paired and go to another address.
        self.tickets = Tickets()

    def of(self, owner: str) -> PairingDesk:
        """The desk of the account with the name ``owner``."""
        return self._own.setdefault(owner, PairingDesk(self._changed))

    def claim(self, value: str, agent: str, at: str) -> PairingRequest | None:
        """Use up the code ``value`` of any desk for a device that came to the address
        ``at``; a wrong one counts at all of them."""
        desks = [self.main, *self._own.values()]
        right = next((desk for desk in desks if desk.is_code(value)), None)
        if right is not None:
            return right.claim(value, agent, at=at)
        for desk in desks:
            desk.claim(value, agent)
        return None

    def look(self, ticket: str, at: str) -> tuple[PairingRequest | None, str]:
        """The request behind a ticket at the address ``at``, and the account whose
        phone it is."""
        for owner, desk in [("", self.main), *self._own.items()]:
            request = desk.look_again(ticket, at)
            if request is not None:
                return request, owner
        return None, ""

    def came_in(self, device_id: str) -> None:
        """A device has used its secret: see :meth:`PairingDesk.came_in`."""
        for desk in (self.main, *self._own.values()):
            desk.came_in(device_id)

    def new_code(self) -> str:
        """Show a code to whoever runs this KT."""
        return self.main.new_code()

    def leave(self, at: str | None, last: bool) -> None:
        """The address ``at`` closes: see :meth:`PairingDesk.leave`."""
        for desk in (self.main, *self._own.values()):
            desk.leave(at, last)


__all__ = ["PairingDesks", "TICKET_SECONDS", "Tickets"]
