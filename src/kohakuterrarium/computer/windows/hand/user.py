"""What the user does at their own desktop, as far as the desk has to know it."""

import threading
import time
from collections.abc import Callable

LOOK_EVERY_S = 0.015
# So long after a key or a click the user still counts as working in a window.
WORKS_S = 2.0
# A window that comes to the front this soon after an input was wanted by the user.
WANTED_MS = 500


class FrontGuard:
    """Gives the front back to the user when a program of the desk takes it by itself."""

    def __init__(self, api, is_ours: Callable[[int], bool]) -> None:
        self._api = api
        self._is_ours = is_ours
        self._users = api.front()

    def look(self) -> bool:
        """Look once; whether the front was given back."""
        front = self._api.front()
        if not front or front == self._users:
            return False
        ours = self._is_ours(front) and not self._goes_with_the_users(front)
        if not ours or self._api.idle_ms() < WANTED_MS:
            self._users = front
            return False
        return self._api.bring_front(self._users)

    def _goes_with_the_users(self, front: int) -> bool:
        """A dialog of the window the user has in front belongs there."""
        return self._api.main_of(front) == self._api.main_of(self._users)


class UserWatch:
    """Knows in which window the user typed or clicked last, never what.

    Moving the mouse without a button is not work. Windows gives no names of keys
    here, only the time of the last input.
    """

    def __init__(self, api, clock: Callable[[], float] = time.monotonic) -> None:
        self._api = api
        self._clock = clock
        self._input = api.last_input()
        self._pointer = api.pointer()
        self._window = 0
        self._when = -WORKS_S

    def look(self) -> None:
        said, pointer = self._api.last_input(), self._api.pointer()
        worked = said != self._input and pointer == self._pointer
        if worked or self._api.button_is_down():
            self._window = self._api.main_of(self._api.front())
            self._when = self._clock()
        self._input, self._pointer = said, pointer

    def works_in(self, window: int) -> bool:
        """Whether the user types or clicks in this window, or a dialog of it, now."""
        recent = self._clock() - self._when < WORKS_S
        return recent and self._api.main_of(window) == self._window


def keep_looking(*lookers: Callable[[], object]) -> None:
    """Ask each of them many times a second, for as long as this process runs."""

    def loop() -> None:
        while True:
            for look in lookers:
                look()
            time.sleep(LOOK_EVERY_S)

    threading.Thread(target=loop, daemon=True).start()
