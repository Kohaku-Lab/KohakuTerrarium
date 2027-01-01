"""Pairing one device: a one-time code, a number to compare, and an answer.

The computer shows a short code, which can also be typed. The device that brings it gets a
number and waits. A person whom KT knows sees the same number and allows or refuses. There is one code
and one waiting device at a time.
"""

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

CODE_SECONDS = 5 * 60
REQUEST_SECONDS = 5 * 60
# There are 31 ** 8 codes, and somebody still has to allow who brings the right one. So
# few tries find none, and so many keep a stranger from voiding it again and again.
MAX_WRONG_CODES = 1000
# Without signs that are easily taken for one another.
_SIGNS = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
_CODE_CHARS = 8

Answer = Literal["waiting", "allowed", "refused"]


@dataclass
class _Code:
    value: str
    expires_at: float
    wrong: int = 0


@dataclass
class PairingRequest:
    """A device that brought the code and waits for the answer."""

    id: str
    ticket: str
    number: str
    device: str
    expires_at: float
    # The website of a page; empty for a device.
    page: str = ""
    # The address it came to, the only one where it can hear the answer.
    at: str = ""
    answer: Answer = "waiting"
    # The device it became, until that came in with what it was given.
    device_id: str = ""


def shown(code: str) -> str:
    """A code as people read it: two groups of four."""
    return f"{code[:4]}-{code[4:]}"


def _typed(value: str) -> str:
    return "".join(sign for sign in value.upper() if sign.isalnum())


def _same(supplied: str, expected: str) -> bool:
    return secrets.compare_digest(
        supplied.encode("utf-8", "replace"), expected.encode("utf-8")
    )


class PairingDesk:
    """The code that is shown now and the device that waits now."""

    def __init__(
        self, changed: Callable[[], None], clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._changed = changed
        self._clock = clock
        self._code: _Code | None = None
        self._request: PairingRequest | None = None
        self.voided = False

    @property
    def code(self) -> str | None:
        """The code that can be used now."""
        if self._code is not None and self._code.expires_at <= self._clock():
            self._code = None
            self._changed()
        return self._code.value if self._code else None

    @property
    def request(self) -> PairingRequest | None:
        """The device that waits for an answer, or was allowed and is not in yet."""
        if self._request is not None and self._request.expires_at <= self._clock():
            self._request = None
            self._changed()
        return self._request

    def seconds_left(self) -> int:
        """How long the shown code or the waiting device stays valid."""
        current = self.request or (self._code if self.code else None)
        return max(0, int(current.expires_at - self._clock())) if current else 0

    def new_code(self) -> str:
        """Show another code; the earlier one and a waiting device are dropped."""
        self._request = None
        self.voided = False
        self._code = _Code(self._new_value(), self._clock() + CODE_SECONDS)
        self._changed()
        return self._code.value

    def _new_value(self) -> str:
        return "".join(secrets.choice(_SIGNS) for _ in range(_CODE_CHARS))

    def clear(self) -> None:
        """Drop the code and the waiting device."""
        self._code = self._request = None
        self.voided = False
        self._changed()

    def leave(self, at: str | None, last: bool) -> None:
        """The address ``at`` closes: who came to it waits no more. The code is good at
        the others, unless it was the last one."""
        if last:
            self.clear()
        elif self._request is not None and self._request.at == at:
            self._request = None
            self._changed()

    def is_code(self, value: str) -> bool:
        """Whether ``value``, as somebody typed it, is the code that can be used now."""
        return self.code is not None and _same(_typed(value), self._code.value)

    def claim(
        self, value: str, agent: str, page: str = "", at: str = ""
    ) -> PairingRequest | None:
        """Use the code up for one device; None when it is not the current one."""
        if self.code is None:
            return None
        if not _same(_typed(value), self._code.value):
            self._note_wrong(page)
            return None
        self._code = None
        self._request = PairingRequest(
            id=secrets.token_hex(8),
            ticket=secrets.token_urlsafe(32),
            number=f"{secrets.randbelow(10_000):04d}",
            device=agent,
            expires_at=self._clock() + REQUEST_SECONDS,
            page=page,
            at=at,
        )
        self._changed()
        return self._request

    def _note_wrong(self, page: str) -> None:
        self._code.wrong += 1
        if self._code.wrong >= MAX_WRONG_CODES:
            self._code, self.voided = None, True
            self._changed()

    def answer(self, request_id: str, allow: bool) -> bool:
        """Allow or refuse the waiting device; False when it is not that one."""
        request = self.request
        if request is None or request.id != request_id or request.answer != "waiting":
            return False
        request.answer = "allowed" if allow else "refused"
        self._changed()
        return True

    def look_at(self, ticket: str, at: str) -> PairingRequest | None:
        """The request behind a ticket, for a device that asks at the address ``at``."""
        here = self._request is not None and self._request.at == at
        return self.look(ticket) if here else None

    def look_again(self, ticket: str, at: str) -> PairingRequest | None:
        """The same for a device that may ask again once it is allowed, until it
        :meth:`came_in`: the answer may be lost."""
        request = self.request
        if request is None or request.answer != "allowed" or request.at != at:
            return self.look_at(ticket, at)
        return request if _same(ticket, request.ticket) else None

    def came_in(self, device_id: str) -> None:
        """The device that was allowed has its secret: its ticket is over."""
        if self._request is not None and self._request.device_id == device_id:
            self._request = None
            self._changed()

    def look(self, ticket: str, page: str = "") -> PairingRequest | None:
        """The request behind a device's ticket; an answered one is handed out once."""
        request = self.request
        if request is None or not _same(ticket, request.ticket):
            return None
        if request.page != page:
            return None
        if request.answer != "waiting":
            self._request = None
            self._changed()
        return request


__all__ = [
    "CODE_SECONDS",
    "MAX_WRONG_CODES",
    "PairingDesk",
    "PairingRequest",
    "shown",
]
