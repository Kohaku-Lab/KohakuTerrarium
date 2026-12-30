"""The windows of one desk: which belong on it, where they lie, and which is on top."""

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from PIL import Image

from kohakuterrarium.computer.macos.hand.owners import Owners
from kohakuterrarium.computer.macos.hand.sight import (
    DIALOG,
    OTHER,
    SHEET,
    WINDOW,
    DeskWindow,
    has_place,
)

SIZE = (1600, 1000)
BROWSER = (1280, 900)
# So long a new window is tried to be put inside the desk.
PLACED_WITHIN_S = 5.0
# One smaller than this is no window to work in.
SMALLEST = 40
DIALOG_OF = "dialog of {title}"


class MacDesk:
    """A part of the main monitor in which the windows of one creature lie.

    They lie behind the windows of the user. Which one is on top for the creature is
    kept here, as the order on the monitor belongs to the user. A window of the user
    that is taken in stays where it is on the monitor, and is only drawn on the desk.
    """

    def __init__(
        self, api, owners: Owners, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._api = api
        self._owners = owners
        self._clock = clock
        self._order: list[int] = []
        # windows of the user on the desk, with their scale
        self._taken: dict[int, float] = {}
        # own windows that were not put inside the desk yet, since when
        self._unplaced: dict[int, float] = {}
        left, top, width, height = api.work_area()
        self._corner = left, top
        self.size = min(SIZE[0], width), min(SIZE[1], height)

    def for_a_browser(self) -> tuple[int, int, int, int]:
        """Where a window for websites goes, on the monitor."""
        width, height = min(BROWSER[0], self.size[0]), min(BROWSER[1], self.size[1])
        return *self._corner, width, height

    def is_own(self, window: int) -> bool:
        """Whether it came with the work of the creature."""
        return window in self._owners.own()

    def holds_the_users(self, process: int) -> bool:
        """Whether a program has a window of the user, maybe put away."""
        there = [*self._api.windows(), *self._api.elsewhere()]
        own = self._owners.own()
        return any(
            window.process == process
            and window.layer == 0
            and window.title
            and window.id not in own
            for window in there
        )

    @contextmanager
    def acting_on(self, window: DeskWindow) -> Iterator[None]:
        """While something is done in a window, what comes of it is the creature's."""
        step = self._owners.begin(on=window.id, process=window.process)
        try:
            yield
        finally:
            self._owners.end(step)

    def press_in_panel(self, window: DeskWindow, key: str) -> bool | None:
        """Answer an Open or Save panel with its button; ``None`` for another window,
        ``False`` when the button takes no press yet."""
        with self.acting_on(window):
            return self._api.press_in_panel(window, key)

    def click_in_panel(self, window: DeskWindow, x: float, y: float, count: int):
        """Click at a point of the desk in an Open or Save panel; whether it did."""
        inner_x, inner_y = window.inside(x, y)
        with self.acting_on(window):
            for there in self._api.lookup({window.id}):
                if not has_place(there.box):
                    continue
                at = there.box[0] + inner_x, there.box[1] + inner_y
                return self._api.click_in_panel(there, *at, count)
        return False

    def field_in_panel(self, window: DeskWindow):
        """The field in use of an Open or Save panel; ``None`` for another window."""
        there = self._api.lookup({window.id})
        return self._api.field_in_panel(there[0]) if there else None

    def picture(self, window: DeskWindow) -> Image.Image | None:
        """A window alone, as the window server has it."""
        return self._api.picture(window.id)

    def windows(self) -> list[DeskWindow]:
        """The windows of the desk, the lowest first; new ones are put in their place."""
        seen = {window.id: window for window in self._api.windows()}
        for window in seen.values():
            self._owners.kind(window)
        wanted = {w for w in self._owners.own() | self._taken.keys()}
        hidden = {w.id: w for w in self._api.lookup(wanted - seen.keys())}
        gone = wanted - seen.keys() - hidden.keys()
        self._owners.forget(gone)
        self._taken = {w: scale for w, scale in self._taken.items() if w not in gone}
        there = {
            number: window
            for number, window in (hidden | seen).items()
            if self._belongs(number) and has_place(window.box)
        }
        self._order = [number for number in self._order if number in there]
        # the front one comes first in what the window server says
        for number in reversed(list(there)):
            if number not in self._order:
                self._order.append(number)
                if self.is_own(number) and self._sort(number) != OTHER:
                    self._unplaced[number] = self._clock()
        for number in list(self._unplaced):
            self._place(there.get(number))
        for window in hidden.values():
            if window.id in there and self._api.is_put_away(window):
                self._api.bring_back(window)
        mains = {self._owners.main_of(number) for number in there}
        covered = self._api.lookup(mains - there.keys())
        frames = {w.id: w.box for w in covered if has_place(w.box)}
        frames |= {number: window.box for number, window in there.items()}
        return [self._described(there[number], frames) for number in self._order]

    def others(self) -> list:
        """The windows the user has open that are not on the desk, the front one first."""
        return [
            window
            for window in (*self._api.windows(), *self._api.elsewhere())
            if window.layer == 0
            and window.title
            and min(window.box[2:]) >= SMALLEST
            and not self._belongs(window.id)
        ]

    def take_in(self, window) -> None:
        """Draw a window of the user on the desk, smaller when it does not fit."""
        if not window.seen and self._api.is_put_away(window):
            self._api.bring_back(window)
        _, _, width, height = window.box
        fits = min(self.size[0] / max(1, width), self.size[1] / max(1, height))
        self._taken[window.id] = min(1.0, fits)
        self._order = [number for number in self._order if number != window.id]

    def raise_up(self, window: DeskWindow) -> None:
        """Put a window on top for the creature, with the dialogs that belong to it."""
        moved = [w for w in self._order if self._owners.main_of(w) == window.main]
        moved.sort(key=lambda number: number != window.main)
        self._order = [w for w in self._order if w not in moved] + moved

    def _belongs(self, window: int) -> bool:
        return self.is_own(window) or self._owners.main_of(window) in self._taken

    def _sort(self, window: int) -> str:
        return self._owners.sort_of(window)

    def _place(self, window) -> None:
        """Put a window of the creature inside the desk, once its program answers."""
        if window is None:
            return
        if self._sort(window.id) == OTHER or (
            self._clock() - self._unplaced[window.id] > PLACED_WITHIN_S
        ):
            del self._unplaced[window.id]
            return
        left, top, width, height = window.box
        x, y = left - self._corner[0], top - self._corner[1]
        fits_width, fits_height = min(width, self.size[0]), min(height, self.size[1])
        fits_x = min(max(0, x), self.size[0] - fits_width)
        fits_y = min(max(0, y), self.size[1] - fits_height)
        if (x, y, width, height) == (fits_x, fits_y, fits_width, fits_height):
            del self._unplaced[window.id]
            return
        corner = self._corner[0] + fits_x, self._corner[1] + fits_y
        if self._api.put(window, (*corner, fits_width, fits_height)):
            del self._unplaced[window.id]

    def _described(self, window, frames: dict[int, tuple]) -> DeskWindow:
        left, top, width, height = window.box
        main, sort = self._owners.main_of(window.id), self._sort(window.id)
        scale = self._taken.get(main, 1.0)
        # what is taken in lies in the corner of the desk, its dialogs beside it
        is_users = main in self._taken
        corner = frames[main][:2] if is_users and main in frames else self._corner
        title = window.title
        if not title and sort in (DIALOG, SHEET):
            title = DIALOG_OF.format(title=self._title_of(main))
        return DeskWindow(
            window.id,
            window.process,
            title,
            round((left - corner[0]) * scale),
            round((top - corner[1]) * scale),
            max(1, round(width * scale)),
            max(1, round(height * scale)),
            main,
            sort if sort else WINDOW,
            is_users,
            scale,
        )

    def _title_of(self, window: int) -> str:
        return next((there.title for there in self._api.lookup({window})), "")
