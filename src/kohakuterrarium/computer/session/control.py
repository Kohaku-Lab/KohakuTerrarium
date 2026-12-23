"""Who has mouse and keyboard of a screen: the creature or the user."""

import asyncio
import time
from collections.abc import Callable
from typing import Any

from kohakuterrarium.utils.work_clock import waiting_for_person

CREATURE, USER = "creature", "user"
# After this long without input of the user, the panel offers the hand-back.
OFFER_AFTER_S = 180.0
# After this long it happens by itself, so that no creature waits for ever.
RETURN_AFTER_S = 300.0
# A panel that closed or lost its connection may come back within this time.
LEFT_AFTER_S = 10.0
ASK_EVERY_S = 0.5


class Control:
    """The user takes mouse and keyboard, gives them back, or forgets them."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._last_input: float | None = None
        self._left: float | None = None
        self._panels = 0
        self.waiting = 0

    @property
    def holder(self) -> str:
        self._let_expire()
        return CREATURE if self._last_input is None else USER

    def take(self) -> None:
        self._last_input = self._clock()
        self._left = None

    def give_back(self) -> None:
        self._last_input = self._left = None

    def touch(self) -> None:
        """The user did something, or said that they still want it."""
        if self.holder == USER:
            self.take()

    def come(self) -> None:
        """The user opened a panel, or one that lost its connection is back."""
        if self.holder == USER:
            self._left = None
        self._panels += 1

    def leave(self) -> None:
        """One of the user's panels is gone; without the last one nobody is there."""
        self._panels = max(0, self._panels - 1)
        if self._panels == 0 and self.holder == USER:
            self._left = self._clock()

    def state(self) -> dict[str, Any]:
        """What the panel shows; ``returns_in`` is there once the hand-back is offered."""
        holder = self.holder
        shown: dict[str, Any] = {"holder": holder, "waiting": self.waiting > 0}
        if holder == USER:
            idle = self._clock() - self._last_input
            if idle >= OFFER_AFTER_S:
                shown["returns_in"] = max(0, round(RETURN_AFTER_S - idle))
        return shown

    async def free(self, on_wait: Callable[[bool], None] | None = None) -> None:
        """Wait until the creature may use the screen.

        ``on_wait`` hears ``True`` when a wait begins and ``False`` when it ends.
        """
        if self.holder != USER:
            return
        tell = on_wait or (lambda waits: None)
        self.waiting += 1
        tell(True)
        try:
            # the time the user takes counts for no limit of the turn
            with waiting_for_person():
                while self.holder == USER:
                    await asyncio.sleep(ASK_EVERY_S)
        finally:
            self.waiting -= 1
            tell(False)

    def _let_expire(self) -> None:
        if self._last_input is None:
            return
        now = self._clock()
        gone = self._left is not None and now - self._left >= LEFT_AFTER_S
        if gone or now - self._last_input >= RETURN_AFTER_S:
            self.give_back()
