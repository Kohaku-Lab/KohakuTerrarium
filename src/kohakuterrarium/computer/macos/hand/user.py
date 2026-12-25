"""What the user does at their own desktop, as far as the desk has to know it."""

import threading
import time
import traceback
from collections.abc import Callable

LOOK_EVERY_S, AFTER_A_FAULT_S = 0.015, 1.0
# Asking a program for its window in use takes longer.
WINDOW_EVERY_S = 0.1
# So long after a key or a click the user still counts as working in a window.
WORKS_S = 2.0
# With the words of an input method open they think about the next one, so long at most.
COMPOSES_S = 30.0
COMPOSING_EVERY_S = 0.2
# The words to choose from lie in a window of one of these.
METHODS = ("/Input Methods/", "/TextInputUI", "/PressAndHold")
SMALLEST = 20
# A program that comes to the front this soon after a click was wanted by the user.
WANTED_S = 0.6
# When the front is given back, counted from the moment it was taken.
TRY_AFTER_S = (0.0, 0.15, 0.5, 1.2, 2.5)


class UserWatch:
    """Knows in which window the user typed or clicked last, never what.

    Moving the mouse and scrolling are not work.
    """

    def __init__(self, api, clock: Callable[[], float] = time.monotonic) -> None:
        self._api = api
        self._clock = clock
        self._keys, self._buttons = api.keys_pressed(), api.buttons_pressed()
        self._process, self._window, self._when = 0, 0, -WORKS_S
        self._typed = -COMPOSES_S
        self._asked = -COMPOSING_EVERY_S
        self._chose = -WANTED_S
        # programs, with the last time the user worked in them
        self._touched: dict[int, float] = {}

    def look(self) -> None:
        now = self._clock()
        keys, buttons = self._api.keys_pressed(), self._api.buttons_pressed()
        clicked = buttons != self._buttons or self._api.is_held()
        if clicked or self._api.is_switching():
            self._chose = now
        if keys != self._keys:
            self._typed = now
        if clicked or keys != self._keys:
            self._keys, self._buttons = keys, buttons
            self._note(now)
        elif self._is_composing(now):
            self._when = self._touched[self._process] = now

    def _note(self, now: float) -> None:
        self._process = self._api.front()
        self._window = self._api.main_window(self._process) if self._process else 0
        self._when = self._touched[self._process] = now

    def _is_composing(self, now: float) -> bool:
        """Whether an input method shows words to choose from."""
        if now - self._typed > COMPOSES_S or now - self._asked < COMPOSING_EVERY_S:
            return False
        self._asked = now
        return any(
            window.layer > 0
            and min(window.box[2:]) >= SMALLEST
            and any(part in self._api.path(window.process) for part in METHODS)
            for window in self._api.windows()
        )

    def works_in(self, window: int, process: int, within: float = WORKS_S) -> bool:
        """Whether the user types or clicks in this window now."""
        if self._clock() - self._when >= within or process != self._process:
            return False
        # a program that does not say which one of its windows it is may mean any
        return self._window in (0, window)

    def types_beside(self, window: int, process: int, within: float) -> bool:
        """Whether they work in another window of this program, which has its keyboard."""
        recent = self._clock() - self._when < within
        return recent and process == self._process and self._window != window

    def works(self, within: float) -> bool:
        """Whether they work anywhere."""
        return self._clock() - self._when < within

    def touched(self, process: int) -> float:
        """When the user worked in this program last."""
        return self._touched.get(process, float("-inf"))

    def chose(self) -> bool:
        """Whether a click or a shortcut can just have brought a program forward."""
        return self._clock() - self._chose < WANTED_S


class FrontGuard:
    """Gives the front back to the user when a program of the creature takes it.

    ``bring`` puts a program in front, with one of its windows on top.
    """

    def __init__(
        self,
        api,
        owners,
        user: UserWatch,
        bring: Callable[[int, int], object],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._api, self._owners, self._user = api, owners, user
        self._bring = bring
        self._clock = clock
        self._users = api.front()
        self._since, self._tries = 0.0, 0
        self._giving = 0
        # the window of the user in a program that has windows of both
        self._window, self._asked = 0, -WINDOW_EVERY_S

    def look(self) -> None:
        front = self._api.front()
        if not front or front == self._users:
            self._giving = 0
            if front and self._owners.works_with(front):
                self._look_inside(front)
            return
        ours = self._owners.works_with(front) and self._api.path(self._users)
        if not ours or self._user.chose():
            self._users, self._giving = front, 0
            return
        if front != self._giving:
            self._giving, self._since, self._tries = front, self._clock(), 0
        if self._tries == len(TRY_AFTER_S):
            return
        if self._clock() - self._since >= TRY_AFTER_S[self._tries]:
            self._tries += 1
            self._bring(self._users, self._api.main_window(self._users))

    def _look_inside(self, front: int) -> None:
        """Give the front back when it went to the creature's window of the same program."""
        if self._clock() - self._asked < WINDOW_EVERY_S:
            return
        self._asked = self._clock()
        window = self._api.main_window(front)
        is_own = self._owners.main_of(window) in self._owners.own()
        if not is_own or self._user.chose():
            self._window = window
        elif self._window and self._owners.is_at_work():
            self._bring(front, self._window)


def keep_looking(*lookers: Callable[[], object]) -> None:
    """Ask each of them many times a second, for as long as this process runs."""

    def loop() -> None:
        while True:
            try:
                for look in lookers:
                    look()
                pause = LOOK_EVERY_S
            except Exception:
                traceback.print_exc()
                pause = AFTER_A_FAULT_S
            time.sleep(pause)

    threading.Thread(target=loop, daemon=True).start()
