"""The desks of one address: the one of whoever runs this KT, and one per account.

A person with an account brings a phone of their own in without the code, the question or
the list of anybody else. The phone proves nothing but itself: it still has to log in.
"""

from collections.abc import Callable

from kohakuterrarium.api.remote_access.pairing.desk import PairingDesk, PairingRequest


class PairingDesks:
    """What the entrance asks about codes and tickets, whoever they are of."""

    def __init__(self, changed: Callable[[], None]) -> None:
        self._changed = changed
        self.main = PairingDesk(changed)
        self._own: dict[str, PairingDesk] = {}

    def of(self, owner: str) -> PairingDesk:
        """The desk of the account with the name ``owner``."""
        return self._own.setdefault(owner, PairingDesk(self._changed))

    def claim(self, value: str, agent: str) -> PairingRequest | None:
        """Use up the code ``value`` of any desk; a wrong one counts at all of them."""
        desks = [self.main, *self._own.values()]
        right = next((desk for desk in desks if desk.is_code(value)), None)
        if right is not None:
            return right.claim(value, agent)
        for desk in desks:
            desk.claim(value, agent)
        return None

    def look(self, ticket: str) -> tuple[PairingRequest | None, str]:
        """The request behind a ticket, and the account whose phone it is."""
        for owner, desk in [("", self.main), *self._own.items()]:
            request = desk.look(ticket)
            if request is not None:
                return request, owner
        return None, ""

    def new_code(self) -> str:
        """Show a code to whoever runs this KT."""
        return self.main.new_code()

    def clear(self) -> None:
        """Drop every code and every waiting device."""
        for desk in (self.main, *self._own.values()):
            desk.clear()


__all__ = ["PairingDesks"]
