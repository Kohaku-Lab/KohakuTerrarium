"""The pointer of the user while the driver borrows it."""

import asyncio
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

# The driver rounds a point its own way.
_NEAR = 2
# The pointer jumps to a click this long after the driver called it done, at most.
JUMPS_WITHIN_S = 0.2
_ASK_EVERY_S = 0.005
# What Windows says about a click may come a little after it.
_ENDS_S = 0.05

Spot = tuple[int, int]


class BorrowedPointer:
    """Some programs hear only a click made with the pointer, as those written with Tk.

    Meanwhile the pointer and its buttons are not the user's; after the click it is put
    back where they had it, unless they moved it on.
    """

    def __init__(self, api, clock: Callable[[], float] = time.monotonic) -> None:
        self._api = api
        self._clock = clock
        # where the driver clicks, where the pointer was, and the last input before it
        self._click: tuple[Spot, Spot, int] | None = None
        self._ended = -_ENDS_S

    @asynccontextmanager
    async def clicking(self, spot: Spot | None) -> AsyncIterator[None]:
        """The driver clicks at ``spot`` of the monitors, with the pointer or without."""
        before = self._api.pointer()
        if spot is not None:
            self._click = spot, before, self._api.last_input()
        try:
            yield
            until = self._clock() + JUMPS_WITHIN_S
            while self.is_borrowed() and self._clock() < until:
                if self._api.pointer() != before and self._is_at(spot):
                    self._api.put_pointer(before)
                    self._ended = self._clock()
                    break
                await asyncio.sleep(_ASK_EVERY_S)
        finally:
            self._click = None

    def is_borrowed(self) -> bool:
        """Whether an input that comes now is the driver's."""
        if self._clock() - self._ended < _ENDS_S:
            return True
        if (click := self._click) is None:
            return False
        spot, before, last = click
        untouched = self._api.pointer() == before or self._is_at(spot)
        return untouched and self._api.last_input() != last

    def _is_at(self, spot: Spot) -> bool:
        pairs = zip(spot, self._api.pointer())
        return all(abs(one - other) <= _NEAR for one, other in pairs)
