"""What the user does at their own desktop, as far as the desk has to know it."""

import threading
import time
from collections.abc import Callable

from kohakuterrarium.computer.windows.hand.desk import WindowsDesk

LOOK_EVERY_S = 0.015
# A letter typed while another window has the front goes there.
LOOK_CLOSELY_S = 0.002
# So long after a key or a click the user still counts as working in a window.
WORKS_S = 2.0
# A closing menu has the front for so long at most; then its window gives it back.
MENU_S = 0.05
# When the front is given back, counted from the moment it was taken.
TRY_AFTER_S = (0.0, 0.05, 0.6, 1.2, 2.5)
# A window that comes to the front this soon after an input was wanted by the user.
WANTED_S = 0.5


class FrontGuard:
    """Gives the front back to the user when a program of the desk takes it by itself."""

    def __init__(
        self, api, desk: WindowsDesk, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._api = api
        self._desk = desk
        self._clock = clock
        self._users = api.front()
        self._clicked = -WANTED_S
        # windows that were minimised to give up the front
        self._stepped_back: set[int] = set()
        # the window that has the front and is not to, since when, and how many tries
        self._giving, self._first = 0, 0.0
        self._tries = 0

    def look(self) -> bool:
        """Look once; whether the front was given back."""
        if self._api.button_is_down():
            self._clicked = self._clock()
        front = self._api.front()
        if self._stepped_back:
            self._open_again(front)
        if not front or front == self._users:
            self._giving = 0
            return False
        if not self._api.is_shown(front):
            # a new window that is not there yet cannot be minimised either
            return False
        if self._desk.is_closing_menu(front):
            if self._clock() - self._since(front) < MENU_S:
                return False
            front = self._desk.acted_in() or front
        called_up = self._desk.called_up(front)
        acted_on = self._desk.acted_on(front)
        ours = called_up or (
            (acted_on or self._desk.belongs(front))
            and not self._goes_with_the_users(front)
        )
        if ours and not self._is_open(self._users):
            # they closed theirs or put it away, and Windows went on to the next one
            ours = self._desk.is_own(front)
            self._users = self._next_of_the_user() if ours else front
        if not ours or self._is_wanted(front, called_up or acted_on):
            self._users = front
            return False
        if not (called_up or acted_on or self._desk.is_own(front)):
            return self._api.bring_front(self._users)
        self._give_back(front, called_up and self._desk.was_put_away(front))
        return True

    def _since(self, front: int) -> float:
        """Since when this window has the front that is not to have it."""
        if self._giving != front:
            self._giving, self._first, self._tries = front, self._clock(), 0
        return self._first

    def _give_back(self, front: int, put_away: bool) -> None:
        """Windows lets a process set the front once; after that, or when that did
        nothing, a window that is minimised passes the front on.

        Some programs keep it while they start: it is tried again a few times, further
        and further apart, and the window is left behind the others then.
        """
        since = self._since(front)
        if self._tries == len(TRY_AFTER_S):
            if self._api.is_minimised(front) and not put_away:
                self._desk.show_again(front)
            return
        if self._clock() - since < TRY_AFTER_S[self._tries]:
            return
        self._tries += 1
        self._desk.went_back(front)
        self._desk.listening.note(front)
        gone = self._tries == 1 and self._api.bring_front(self._users)
        if gone and not put_away:
            return
        if self._api.is_minimised(front):
            # it can keep the front all the same; shown again, it can pass it on
            self._desk.show_again(front)
        if not put_away:
            self._stepped_back.add(front)
        self._api.minimise(front)

    def _is_open(self, window: int) -> bool:
        there = window in self._api.windows()
        return there and not self._api.is_minimised(window)

    def _next_of_the_user(self) -> int:
        """The highest window of the user that is open, or 0."""
        return next(
            (
                window
                for window in self._api.windows()
                if not self._desk.is_own(window)
                and not self._api.is_minimised(window)
                and not self._api.is_furniture(window)
                and self._api.title(window)
            ),
            0,
        )

    def _is_wanted(self, window: int, is_worked_in: bool) -> bool:
        """Whether the user went to this window with a click or a key.

        One that has just come, or in which the creature does something now, took the
        front from under their hands, except when they clicked on it.
        """
        if self._api.idle_ms() >= WANTED_S * 1000:
            return False
        if not is_worked_in and not self._desk.just_came(window):
            return True
        left, top, width, height = self._api.frame(window)
        x, y = self._api.pointer()
        inside = left <= x < left + width and top <= y < top + height
        return inside and self._clock() - self._clicked < WANTED_S

    def _open_again(self, front: int) -> None:
        """Show the windows that stepped back once more, without the front."""
        # a packaged program that is still opening is not to be seen for a moment
        self._stepped_back &= set(self._api.all_windows())
        for window in self._stepped_back & set(self._api.windows()) - {front}:
            if self._api.is_minimised(window):
                self._desk.show_again(window)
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


def keep_looking(
    *lookers: Callable[[], object], closely: Callable[[], bool] = lambda: False
) -> None:
    """Ask each of them many times a second, for as long as this process runs; more
    often while ``closely`` says so."""

    def loop() -> None:
        while True:
            for look in lookers:
                look()
            time.sleep(LOOK_CLOSELY_S if closely() else LOOK_EVERY_S)

    threading.Thread(target=loop, daemon=True).start()
