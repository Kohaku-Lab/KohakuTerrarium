"""The windows of one desk: which belong on it, where they lie, and which is on top."""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from kohakuterrarium.computer.windows.hand import qt, tk
from kohakuterrarium.computer.windows.hand.desk.arrivals import (
    CREATURES,
    USERS,
    Arrivals,
)
from kohakuterrarium.computer.windows.hand.desk.documents import Documents
from kohakuterrarium.computer.windows.hand.desk.listening import Listening

SIZE = (1600, 1000)
BROWSER = (1280, 900)
# A window that gave up the front is shown again and in its size before that.
BACK_WITHIN_S = 1.0


@dataclass(frozen=True)
class DeskWindow:
    """A window on the desk; the box is in pixels of the desk.

    ``scale`` is how much smaller it is there than on the monitor. ``users`` marks a
    window the creature uses for the user, beside those of its own programs.
    """

    id: int
    process: int
    title: str
    x: int
    y: int
    width: int
    height: int
    enabled: bool = True
    users: bool = False
    scale: float = 1.0

    def holds(self, x: float, y: float) -> bool:
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height

    def inside(self, x: float, y: float) -> tuple[float, float]:
        """A point of the desk, in pixels of the window as it really is."""
        return (x - self.x) / self.scale, (y - self.y) / self.scale


class WindowsDesk:
    """A part of the first monitor in which the programs of one creature lie.

    They lie behind the windows of the user. Which one is on top for the creature is
    kept here, as the order on the monitor belongs to the user. A window of the user
    that is taken in stays where it is on the monitor, and is only drawn on the desk.
    So is a window of a program of the creature that opened with tabs of the user.
    """

    def __init__(self, api, arrivals: Arrivals, documents: Documents) -> None:
        self._api = api
        self._arrivals = arrivals
        self.documents = documents
        self.listening = Listening(api)
        self._order: list[int] = []
        # windows of the user on the desk, with their scale
        self._taken: dict[int, float] = {}
        # own windows that were not put inside the desk yet
        self._unplaced: set[int] = set()
        # windows that are minimised for a moment, as they lay before, and since when
        self._stepped_back: dict[int, tuple[DeskWindow, float]] = {}
        # those of them that Windows was told to show once more
        self._shown_again: set[int] = set()
        left, top, width, height = api.work_area()
        self._corner = left, top
        self.size = min(SIZE[0], width), min(SIZE[1], height)

    def for_a_browser(self) -> tuple[int, int, int, int]:
        """Where a window for websites goes, on the monitor."""
        width, height = min(BROWSER[0], self.size[0]), min(BROWSER[1], self.size[1])
        return *self._corner, width, height

    def main_of(self, window: DeskWindow) -> int:
        return self._api.main_of(window.id)

    def draws_page(self, window: int) -> bool:
        """Whether a browser is underneath, as in VS Code."""
        return self._api.page_box(window) is not None

    def is_drawn_by_qt(self, window: int, spot: tuple[int, int]) -> bool:
        """Whether Qt draws what lies at a spot of the monitors; the bar with the title
        is mostly of Windows."""
        named = qt.is_of_qt(self._api.class_of(window))
        return named and self._api.is_inside(window, *spot)

    def loses_clicks(self, window: int, spot: tuple[int, int]) -> bool:
        """Whether nothing in the background can click what lies at a spot."""
        if not tk.is_of_tk(self._api.class_of(window)):
            return False
        parts = self._api.parts_at(window, *spot)
        return bool(parts) and tk.is_button(self._api.class_of(parts[0]))

    def loses_drags(self, window: int, spot: tuple[int, int]) -> bool:
        """The same for a drag that begins there."""
        named = tk.is_of_tk(self._api.class_of(window))
        return named and self._api.is_inside(window, *spot)

    def is_turned_to(self, window: int) -> bool:
        """Whether a click has to make it the window its program works in."""
        return qt.is_worked_in(self._api.class_of(window))

    def is_dialog_of_qt(self, window: int) -> bool:
        return self.is_turned_to(window) and self._api.owner(window) != 0

    def takes_keys_for(self, window: int) -> int:
        """The window that gets the keys of this one: a palette of Qt leaves them to
        the window its program works in."""
        name = self._api.class_of(window)
        if not qt.is_of_qt(name) or qt.is_worked_in(name):
            return window
        return self._api.works_in(window) or window

    def title_of(self, window: int) -> str:
        return self._api.title(window)

    def is_own(self, window: int) -> bool:
        """Whether it came with the work of the creature."""
        return self._arrivals.kind(window) != USERS

    def is_to_close(self, window: int) -> bool:
        """Whether it goes at the end; one the user may have opened stays."""
        return self._arrivals.kind(window) == CREATURES

    def called_up(self, window: int) -> bool:
        """Whether a step brought a window forward that the user had open before."""
        return self._arrivals.called_up(window)

    def just_came(self, window: int) -> bool:
        return self._arrivals.just_came(window)

    def acted_on(self, window: int) -> bool:
        return self._arrivals.acted_on(window)

    def acted_in(self) -> int:
        """The window in which something is done now, or 0."""
        return next((there for there in self._order if self.acted_on(there)), 0)

    def is_at_work(self) -> bool:
        """Whether something is being done now that can bring a window forward."""
        return self._arrivals.is_at_work()

    @contextmanager
    def acting_on(self, window: int) -> Iterator[None]:
        """While something is done in a window, it does not get the front by it."""
        step = self._arrivals.begin(on=window)
        try:
            yield
        finally:
            self._arrivals.end(step)

    def is_closing_menu(self, window: int) -> bool:
        """Whether it has no title and is of a program in which a step does something:
        the front goes on from it to a window of that program."""
        if self._api.title(window):
            return False
        process = self._api.process_of(window)
        return any(
            self._api.process_of(there) == process and self.acted_on(there)
            for there in self._order
        )

    def went_back(self, window: int) -> None:
        self._arrivals.went_back(window)

    def steps_back(self, window: int) -> None:
        """A window is minimised now to give up the front, and comes back at once."""
        self._shown_again.discard(window)
        if self.belongs(window) and window not in self._stepped_back:
            self._stepped_back[window] = self._described(window), time.monotonic()

    def is_whole(self) -> bool:
        """Whether every window that stepped back is there again as it lay before."""
        self.windows()
        return not self._stepped_back

    def _as_before(self, window: int) -> DeskWindow | None:
        """How a window lay that stepped back and is not there again."""
        before, since = self._stepped_back.get(window, (None, 0.0))
        if before is None:
            return None
        now = self._described(window)
        is_back = (now.width, now.height) == (before.width, before.height)
        is_back = is_back and not self._api.is_minimised(window)
        # Windows minimises a window some time after it was told to
        is_back = is_back and window in self._shown_again
        is_gone = window not in self._api.windows()
        if is_back or is_gone or time.monotonic() - since > BACK_WITHIN_S:
            self._stepped_back.pop(window, None)
        return before if window in self._stepped_back else None

    def show_again(self, window: int) -> None:
        """Show a window that gave up the front; one of the user where it lay."""
        above = 0 if self.is_own(window) else self._arrivals.above(window)
        self._api.show_behind(window, above)
        self._shown_again.add(window)

    def was_put_away(self, window: int) -> bool:
        return self._arrivals.was_put_away(window)

    def belongs(self, window: int) -> bool:
        """Which windows are on the desk: those of its own programs, and those taken in."""
        return self.is_own(window) or self._api.main_of(window) in self._taken

    def windows(self) -> list[DeskWindow]:
        """The windows of the desk, the lowest first; new ones are put in their place."""
        there = [window for window in self._api.windows() if self.belongs(window)]
        self._order = [window for window in self._order if window in there]
        self._unplaced &= set(there)
        self.documents.keep(there)
        for window in reversed(there):
            own = self._api.main_of(window) not in self._taken
            if window not in self._order:
                if own:
                    self._welcome(window)
                self._order.append(window)
            elif own:
                if self._api.is_minimised(window):
                    self._api.show_behind(window)
                self._place(window)
        found = [
            before or self._described(window)
            for window in self._order
            if (before := self._as_before(window)) or not self._api.is_minimised(window)
        ]
        return [window for window in found if window.width > 0 and window.height > 0]

    def others(self) -> list[tuple[int, str]]:
        """The windows the user has open that are not on the desk, the front one first."""
        return [
            (window, title)
            for window in self._api.windows()
            if not self.belongs(window)
            and not self._api.owner(window)
            and not self._api.is_furniture(window)
            and (title := self._api.title(window))
        ]

    def take_in(self, window: int) -> None:
        """Draw a window of the user on the desk, smaller when it does not fit."""
        if self._api.is_minimised(window):
            self._api.show_behind(window)
        self._draw_only(window)
        self._order = [w for w in self._order if w != window]

    def _draw_only(self, window: int) -> None:
        _, _, width, height = self._api.frame(window)
        fits = min(self.size[0] / max(1, width), self.size[1] / max(1, height))
        self._taken[window] = min(1.0, fits)

    def raise_up(self, window: int) -> None:
        """Put a window on top for the creature, with the dialogs that belong to it."""
        moved = [window, *(w for w in self._order if self._api.owner(w) == window)]
        self._order = [w for w in self._order if w not in moved] + moved

    def press(self, window: DeskWindow, x: float, y: float) -> bool:
        """Press the push button of a dialog at a point of the desk, if one is there."""
        button = self._api.button_at(window.id, *self.on_screen(window, x, y))
        return bool(button) and self._api.press(button)

    def on_screen(self, window: DeskWindow, x: float, y: float) -> tuple[int, int]:
        """Where a point of the desk in this window lies on the monitors."""
        left, top, _, _ = self._api.frame(window.id)
        inner_x, inner_y = window.inside(x, y)
        return round(left + inner_x), round(top + inner_y)

    def _welcome(self, window: int) -> None:
        """Put a new window behind those of the user, and inside the desk."""
        self._api.show_behind(window)
        # a program with a window may hold work, and does not end with the hand
        self._api.unbind_children()
        self._unplaced.add(window)
        self._place(window)

    def _place(self, window: int) -> None:
        """Put a window inside the desk, once it is certain that it holds nothing of
        the user."""
        self._look_inside(window)
        if window not in self._unplaced or self.documents.is_uncertain(window):
            return
        self._unplaced.discard(window)
        if not self._api.title(window) or window in self._taken:
            return
        left, top, width, height = self._api.frame(window)
        x, y = left - self._corner[0], top - self._corner[1]
        fits_width, fits_height = min(width, self.size[0]), min(height, self.size[1])
        fits_x = min(max(0, x), self.size[0] - fits_width)
        fits_y = min(max(0, y), self.size[1] - fits_height)
        if (x, y, width, height) != (fits_x, fits_y, fits_width, fits_height):
            corner = self._corner[0] + fits_x, self._corner[1] + fits_y
            self._api.put(window, (*corner, fits_width, fits_height))

    def meet_new(self) -> None:
        """Learn whose the tabs in new windows are, also while the creature thinks."""
        for window in self._api.windows():
            if self.is_own(window):
                self._meet(window)

    def _meet(self, window: int) -> None:
        if self._arrivals.is_certain(window):
            return
        if not self._api.owner(window) and self._arrivals.is_new(window):
            self.documents.meet(window, self._arrivals.names_of(window))

    def _look_inside(self, window: int) -> None:
        """A window with tabs of the user in it is treated as one of theirs."""
        self._meet(window)
        if window not in self._taken and self.documents.holds_others(window):
            self._draw_only(window)

    def _described(self, window: int) -> DeskWindow:
        left, top, width, height = self._api.frame(window)
        main = self._api.main_of(window)
        scale = self._taken.get(main, 1.0)
        # what is taken in lies in the corner of the desk, its dialogs beside it
        corner = self._api.frame(main)[:2] if main in self._taken else self._corner
        return DeskWindow(
            window,
            self._api.process_of(window),
            self._api.title(window),
            round((left - corner[0]) * scale),
            round((top - corner[1]) * scale),
            round(width * scale),
            round(height * scale),
            self._api.is_enabled(window),
            main in self._taken,
            scale,
        )
