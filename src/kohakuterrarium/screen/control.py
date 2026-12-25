"""Who has mouse and keyboard of a screen: the creature or the user."""

import asyncio
import time
from collections.abc import Callable
from contextvars import ContextVar
from typing import Any

from kohakuterrarium.utils.timing.work_clock import waiting_for_person

CREATURE, USER = "creature", "user"
# What a call of the creature waits for, as its card says it to the user.
USER_HOLDS = "you have the control of the screen"
# After this long without input of the user, the panel offers the hand-back.
OFFER_AFTER_S = 180.0
# After this long it happens by itself, so that no creature waits for ever.
RETURN_AFTER_S = 300.0
# A panel that closed or lost its connection may come back within this time.
LEFT_AFTER_S = 10.0
# Used without taking it over, the screen is the creature's again after this long.
QUIET_AFTER_S = 5.0
ASK_EVERY_S = 0.5

# Hears ``True`` when the call that sets it waits for the user, ``False`` when it goes on.
waits_told: ContextVar[Callable[[bool], None] | None] = ContextVar(
    "waits_told", default=None
)


class Control:
    """The user takes mouse and keyboard, gives them back, or forgets them.

    Using a screen that nobody works at takes nothing over: a short while without
    input is enough for it to be the creature's again.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._last_input: float | None = None
        self._left: float | None = None
        self._panels = 0
        self._in_passing = False
        # the kinds of input of which the creature was not told yet
        self._did: dict[str, None] = {}
        self._on_return: Callable[[list[str]], None] | None = None
        self.waiting = 0
        # whether the user holds a mouse button down
        self.pressed = False

    @property
    def watched(self) -> bool:
        """Whether a panel is open."""
        return self._panels > 0

    @property
    def holder(self) -> str:
        self._let_expire()
        return CREATURE if self._last_input is None else USER

    @property
    def taken_over(self) -> bool:
        """Whether the user has it by more than using it in passing."""
        return self.holder == USER and not self._in_passing

    def take(self) -> None:
        self._last_input = self._clock()
        self._left = None
        self._in_passing = False

    def give_back(self) -> None:
        self._last_input = self._left = self._on_return = None
        self._in_passing = self.pressed = False

    def hand_back(self) -> None:
        """The user says that they are done; whoever asked to be told hears of it."""
        # the time may be over, and then nobody is told
        told = self._on_return if self.holder == USER else None
        self.give_back()
        if told is not None and self.waiting == 0:
            told(list(self._did))

    def on_return(self, told: Callable[[list[str]], None] | None) -> None:
        """Have ``told`` called with what the user did, once they hand the screen back.

        Only while the user has taken it over, and not when it comes back by itself.
        """
        self._on_return = told if self.taken_over else None

    def use(self, did: str = "", *, looking: bool = False) -> None:
        """The user did something on the screen, whoever had it.

        ``looking``: only moved the pointer or scrolled, of which nothing is told.
        """
        in_passing = self._in_passing or self.holder != USER
        self.take()
        self._in_passing = in_passing
        if not looking:
            self._did[did] = None

    def was_used(self) -> bool:
        """Whether the user did something since this was asked last."""
        used = bool(self._did)
        self._did.clear()
        return used

    def touch(self) -> None:
        """The user said that they still want it."""
        if self.holder == USER:
            self._last_input = self._clock()
            self._left = None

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
        shown: dict[str, Any] = {
            "holder": holder,
            "in_passing": self._in_passing,
            "waiting": self.waiting > 0,
        }
        if holder == USER:
            idle = self._clock() - self._last_input
            if idle >= OFFER_AFTER_S:
                shown["returns_in"] = max(0, round(RETURN_AFTER_S - idle))
        return shown

    async def free(self, on_wait: Callable[[bool], None] | None = None) -> None:
        """Wait until the creature may use the screen.

        ``on_wait``, or else :data:`waits_told`, hears when a wait begins and ends.
        """
        if self.holder != USER:
            return
        tell = on_wait or waits_told.get() or (lambda waits: None)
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
        quiet = (
            QUIET_AFTER_S if self._in_passing and not self.pressed else RETURN_AFTER_S
        )
        if gone or now - self._last_input >= quiet:
            self.give_back()
