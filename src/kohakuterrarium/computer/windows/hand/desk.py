"""The windows of one desk: which are its own, where they lie, and which is on top."""

import threading
from dataclasses import dataclass

SIZE = (1600, 1000)
WATCH_EVERY_S = 0.015
# A window that comes to the front this soon after an input was wanted by the user.
WANTED_MS = 500


@dataclass(frozen=True)
class OwnWindow:
    """A window of the desk; the box is in pixels of the desk."""

    id: int
    process: int
    title: str
    x: int
    y: int
    width: int
    height: int
    enabled: bool = True

    def holds(self, x: float, y: float) -> bool:
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height


class OwnDesk:
    """A part of the first monitor in which the programs of one creature lie.

    They lie behind the windows of the user. Which one is on top for the creature is
    kept here, as the order on the monitor belongs to the user.
    """

    def __init__(self, api) -> None:
        self._api = api
        self._order: list[int] = []
        left, top, width, height = api.work_area()
        self._corner = left, top
        self.size = min(SIZE[0], width), min(SIZE[1], height)

    def windows(self) -> list[OwnWindow]:
        """The windows of the desk, the lowest first; new ones are put in their place."""
        own = self._api.children()
        there = [w for w in self._api.windows() if self._api.process_of(w) in own]
        self._order = [window for window in self._order if window in there]
        for window in reversed(there):
            if window not in self._order:
                self._welcome(window)
                self._order.append(window)
            elif self._api.is_minimised(window):
                self._api.show_behind(window)
        found = (self._described(window) for window in self._order)
        return [window for window in found if window.width > 0 and window.height > 0]

    def raise_up(self, window: int) -> None:
        """Put a window on top for the creature, with the dialogs that belong to it."""
        moved = [window, *(w for w in self._order if self._api.owner(w) == window)]
        self._order = [w for w in self._order if w not in moved] + moved

    def _welcome(self, window: int) -> None:
        """Put a new window behind those of the user, and inside the desk."""
        self._api.show_behind(window)
        if not self._api.title(window):
            return
        left, top, width, height = self._api.frame(window)
        x, y = left - self._corner[0], top - self._corner[1]
        fits_width, fits_height = min(width, self.size[0]), min(height, self.size[1])
        fits_x = min(max(0, x), self.size[0] - fits_width)
        fits_y = min(max(0, y), self.size[1] - fits_height)
        if (x, y, width, height) != (fits_x, fits_y, fits_width, fits_height):
            corner = self._corner[0] + fits_x, self._corner[1] + fits_y
            self._api.put(window, (*corner, fits_width, fits_height))

    def _described(self, window: int) -> OwnWindow:
        left, top, width, height = self._api.frame(window)
        return OwnWindow(
            window,
            self._api.process_of(window),
            self._api.title(window),
            left - self._corner[0],
            top - self._corner[1],
            width,
            height,
            self._api.is_enabled(window),
        )


class FrontGuard:
    """Gives the front back to the user when a program of the desk takes it by itself."""

    def __init__(self, api) -> None:
        self._api = api
        self._users = api.front()
        self._over = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._watch, daemon=True).start()

    def stop(self) -> None:
        self._over.set()

    def look(self) -> bool:
        """Look once; whether the front was given back."""
        front = self._api.front()
        if not front or front == self._users:
            return False
        own = self._api.process_of(front) in self._api.children()
        if not own or self._api.idle_ms() < WANTED_MS:
            self._users = front
            return False
        return self._api.bring_front(self._users)

    def _watch(self) -> None:
        while not self._over.wait(WATCH_EVERY_S):
            self.look()
