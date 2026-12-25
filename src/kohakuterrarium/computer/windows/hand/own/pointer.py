"""The pointer of the user while the driver borrows it."""

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

# The driver rounds a point its own way.
_NEAR = 2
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
        self._spot: Spot | None = None
        self._ended = -_ENDS_S

    @contextmanager
    def clicking(self, spot: Spot | None) -> Iterator[None]:
        """The driver clicks at ``spot`` of the monitors, with the pointer or without."""
        before = self._api.pointer()
        self._spot = spot
        try:
            yield
        finally:
            if self._is_there() and self._api.pointer() != before:
                self._ended = self._clock()
                self._api.put_pointer(before)
            self._spot = None

    def is_borrowed(self) -> bool:
        return self._is_there() or self._clock() - self._ended < _ENDS_S

    def _is_there(self) -> bool:
        if self._spot is None:
            return False
        pairs = zip(self._spot, self._api.pointer())
        return all(abs(one - other) <= _NEAR for one, other in pairs)
