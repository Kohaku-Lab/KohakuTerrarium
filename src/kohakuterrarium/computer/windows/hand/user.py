"""What the user does at their own desktop, as far as the desk has to know it."""

import threading
import time
from collections.abc import Callable

from kohakuterrarium.computer.windows.hand.desk import WindowsDesk

LOOK_EVERY_S = 0.015
# So long after a key or a click the user still counts as working in a window.
WORKS_S = 2.0
# A window that comes to the front this soon after an input was wanted by the user.
WANTED_MS = 500


class FrontGuard:
    """Gives the front back to the user when a program of the desk takes it by itself."""

    def __init__(self, api, desk: WindowsDesk) -> None:
        self._api = api
        self._desk = desk
        self._users = api.front()
        # own windows that were minimised to give up the front
        self._stepped_back: set[int] = set()

    def look(self) -> bool:
        """Look once; whether the front was given back."""
        front = self._api.front()
        if self._stepped_back:
            self._open_again(front)
        if not front or front == self._users:
            return False
        called_up = self._desk.called_up(front)
        ours = called_up or (
            self._desk.belongs(front) and not self._goes_with_the_users(front)
        )
        if not ours or self._is_wanted(front):
            if self._is_wanted(front) or not self._desk.is_unfinished(front):
                self._users = front
            return False
        if self._api.bring_front(self._users):
            return True
        # Windows allows that to a process once; a minimised window passes the front on
        if not self._desk.is_own(front):
            if called_up:
                self._put_away_again(front)
            return False
        self._api.minimise(front)
        self._stepped_back.add(front)
        return True

    def _is_wanted(self, window: int) -> bool:
        """Whether the user went to this window with a click or a key.

        One that has just come took the front from under their hands, except when they
        clicked on it.
        """
        if self._api.idle_ms() >= WANTED_MS:
            return False
        if not self._desk.just_came(window):
            return True
        left, top, width, height = self._api.frame(window)
        x, y = self._api.pointer()
        return left <= x < left + width and top <= y < top + height

    def _put_away_again(self, window: int) -> None:
        """A window of the user that a script called up goes back to where it was."""
        if self._desk.was_put_away(window):
            self._api.minimise(window)
        else:
            self._users = window

    def _open_again(self, front: int) -> None:
        """Show the windows that stepped back once more, behind all others."""
        self._stepped_back &= set(self._api.windows())
        for window in self._stepped_back - {front}:
            if self._api.is_minimised(window):
                self._api.show_behind(window)
                self._stepped_back.discard(window)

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
