"""The live picture of a desk for the people who watch it."""

import asyncio
import ctypes
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from PIL import Image, ImageChops

from kohakuterrarium.computer.shared.picture import for_a_person
from kohakuterrarium.computer.windows.hand.desk.desk import DeskWindow
from kohakuterrarium.computer.windows.hand.hand import BACKGROUND

# How often it looks while something moves, and on a desk that stands still.
MOVING_EVERY_S, STILL_EVERY_S = 1 / 30, 0.25
# After a change a window is looked at closely for a moment, so that what goes on moving
# is followed and a blinking caret is not; the one on top also for a while after a step.
CLOSELY_S, MOVES_FOR_S = 0.15, 2.0
# The driver is slow but always right. It is asked now and then whether what Windows
# draws is right, and for the picture of a window that Windows does not draw right.
CHECK_EVERY_S, CHECK_TOP_S, CHECK_SOON_S = 5.0, 2.0, 0.5
# A picture of the driver makes Windows draw a covered window anew, once. So a window that
# was shown old stays with the driver for a while, each time twice as long.
DOUBTS_FOR_S, DOUBTS_MOST_S = 5.0, 60.0
DRIVER_EVERY_S, DRIVER_STILL_EVERY_S = 0.1, 1.0
UNKNOWN_S, SETTLED_S = 0.5, 0.3
REST_AFTER_S = 10.0
# Two pictures are compared by the brightness of this many cells each way.
CELLS, CELL_DIFFERS, MAY_DIFFER = 32, 12, 0.02


@dataclass
class _Seen:
    """What there is of a window: as Windows drew it, and as the driver gave it."""

    drawn: Image.Image | None = None
    given: Image.Image | None = None
    asked: float = 0.0
    # when Windows drew it last, and when it last looked different
    looked: float = 0.0
    changed: float = 0.0
    # until when what Windows draws is not believed, how long that was, and whether it
    # is believed again since the last look of the driver
    doubted_until: float = 0.0
    doubts: float = 0.0
    regained: bool = False


class _NoPrint:
    """Stands for a window that Windows cannot draw on this computer."""

    def take(self, frame: Any) -> tuple[bool, None]:
        return False, None

    def free(self) -> None: ...


class DeskView:
    """Looks at the desk only while somebody waits for a picture.

    Every look that finds something new has a number. Several people may watch: each
    names the number it has seen, so all get the changes from the same looks. Where
    Windows cannot draw windows, the driver gives the pictures, and the answer is ``slow``.
    """

    def __init__(
        self, desk: Any, driver: Any, make_print: Callable[[int], Any], api: Any
    ) -> None:
        self._desk, self._driver, self._api = desk, driver, api
        self._make_print = make_print
        self._prints: dict[int, Any] = {}
        self._seen: dict[int, _Seen] = {}
        self._places: list[tuple[int, ...]] = []
        self._image: Image.Image | None = None
        self._number = 0
        self._looking = asyncio.Lock()
        # the window on top, and when a step last began or ended
        self._top = 0
        self._stepped_on = 0.0
        self._stirred = asyncio.Event()
        # by window: whether what Windows draws of it is what the driver sees
        self._right: dict[int, bool] = {}
        self._asking: asyncio.Task | None = None
        # whether the driver gave something new since the last look
        self._arrived = False
        # when what a step did can be seen, and is compared
        self._settles = 0.0
        self._watching = 0
        self._resting: asyncio.TimerHandle | None = None
        # whether a request runs that may need the driver, which does one thing at a time
        self._busy = False

    @contextmanager
    def beside(self, request: dict[str, Any]) -> Iterator[None]:
        """While a request is done; around a step it looks at once, and closely."""
        step = request["op"] == "step"
        # a script does not need the driver, and may take a minute
        self._busy = not step or request["step"]["do"] != "run"
        if step:
            self._stir()
        try:
            yield
        finally:
            self._busy = False
            if step:
                self._stir()
                self._settles = time.monotonic() + SETTLED_S

    async def answer(self, request: dict[str, Any]) -> dict[str, Any]:
        """The newest look, once it is not the one the viewer has ``seen``."""
        fit = tuple(request["fit"]) if request["fit"] else None
        self._watching += 1
        if self._resting is not None:
            self._resting.cancel()
        try:
            number, data = await self._next(
                request["seen"], fit, request["quality"], request["wait"]
            )
        finally:
            self._watching -= 1
            if not self._watching:
                loop = asyncio.get_running_loop()
                self._resting = loop.call_later(REST_AFTER_S, self._rest)
        slow = any(isinstance(drawn, _NoPrint) for drawn in self._prints.values())
        return {"number": number, "data": data, "slow": slow}

    def _stir(self) -> None:
        self._stepped_on = time.monotonic()
        self._stirred.set()

    def _rest(self) -> None:
        """Keep no pictures of windows that nobody watches."""
        for drawn in self._prints.values():
            drawn.free()
        self._prints, self._seen, self._image = {}, {}, None

    async def _next(
        self, seen: int, fit: tuple[int, int] | None, quality: int, wait: float
    ) -> tuple[int, bytes | None]:
        until = time.monotonic() + wait
        while True:
            self._stirred.clear()
            async with self._looking:
                await self._look()
                number, image = self._number, self._image
            if number != seen:
                data = await asyncio.to_thread(for_a_person, image, fit, quality)
                return number, data
            now = time.monotonic()
            if now >= until:
                return number, None
            due = min(map(self._due, self._seen), default=now + STILL_EVERY_S)
            pause = due - now
            try:
                await asyncio.wait_for(
                    self._stirred.wait(), max(0.001, min(pause, until - now))
                )
            except asyncio.TimeoutError:
                pass

    async def _look(self) -> None:
        there = self._desk.windows()
        self._top = there[-1].id if there else 0
        frames = {window.id: self._api.frame(window.id) for window in there}
        places = [(w.id, w.x, w.y, w.width, w.height) for w in there]
        placed = places != self._places
        changed = await asyncio.to_thread(self._print_due, there, frames, placed)
        await self._ask_where_due(there)
        changed, self._arrived = changed or self._arrived, False
        if self._image is None or changed or placed:
            self._image = await asyncio.to_thread(self._drawn, there)
            self._places = places
            self._number += 1

    def _due(self, window: int) -> float:
        """When Windows is to draw a window again."""
        seen, now = self._seen[window], time.monotonic()
        if seen.looked < self._stepped_on:
            return now
        closely = now < seen.changed + CLOSELY_S
        closely |= window == self._top and now < self._stepped_on + MOVES_FOR_S
        return seen.looked + (MOVING_EVERY_S if closely else STILL_EVERY_S)

    def _print_due(
        self, there: list[DeskWindow], frames: dict[int, Any], placed: bool
    ) -> bool:
        """Have Windows draw the windows whose time has come, or all that were ``placed``
        anew; whether one that is shown so looks different."""
        for gone in self._prints.keys() - frames.keys():
            self._prints.pop(gone).free()
            self._seen.pop(gone, None)
        self._right = {k: v for k, v in self._right.items() if k in frames}
        changed = False
        for window in there:
            if window.id not in self._seen:
                self._seen[window.id] = _Seen()
            seen, now = self._seen[window.id], time.monotonic()
            if not placed and now < self._due(window.id):
                continue
            seen.looked = now
            differs, image = self._taken(window.id, frames[window.id])
            if differs:
                seen.drawn = image
                if self._right.get(window.id, True):
                    seen.changed, changed = time.monotonic(), True
        return changed

    def _taken(self, window: int, frame: Any) -> tuple[bool, Image.Image | None]:
        """Whether Windows draws the window differently now, and how."""
        try:
            if window not in self._prints:
                self._prints[window] = self._make_print(window)
            return self._prints[window].take(frame)
        except (OSError, AttributeError, ctypes.ArgumentError):
            if window in self._prints:
                self._prints[window].free()
            self._prints[window] = _NoPrint()
            return True, None

    async def _ask_where_due(self, there: list[DeskWindow]) -> None:
        """Ask the driver for one window beside the looks; wait a little for it when
        nobody knows yet how that window looks."""
        if self._asking is not None and self._asking.done():
            asking, self._asking = self._asking, None
            asking.result()
        for window in there:
            if self._busy or not self._is_due(window):
                continue
            unknown = self._seen[window.id].asked == 0.0 and not self._right.get(
                window.id
            )
            if self._asking is not None and unknown:
                await asyncio.wait({self._asking}, timeout=UNKNOWN_S)
            if self._asking is None or self._asking.done():
                self._asking = asyncio.create_task(self._ask(window))
                if unknown:
                    await asyncio.wait({self._asking}, timeout=UNKNOWN_S)

    def _is_due(self, window: DeskWindow) -> bool:
        seen = self._seen[window.id]
        now, asked = time.monotonic(), seen.asked
        if self._right.get(window.id):
            every = CHECK_TOP_S if window.id == self._top else CHECK_EVERY_S
            every = CHECK_SOON_S if seen.regained else every
            return now >= asked + every or asked < self._settles <= now
        moving = now - max(self._stepped_on, seen.changed) < MOVES_FOR_S
        return now >= asked + (DRIVER_EVERY_S if moving else DRIVER_STILL_EVERY_S)

    async def _ask(self, window: DeskWindow) -> None:
        seen = self._seen[window.id]
        seen.asked, before = time.monotonic(), seen.drawn
        image = await self._driver.picture(window.process, window.id)
        if image is None or self._seen.get(window.id) is not seen:
            return
        now, was = time.monotonic(), self._right.get(window.id)
        right = _agree(image, before, seen.drawn)
        if not right and was is not False:
            seen.doubts = min(DOUBTS_MOST_S, 2 * seen.doubts or DOUBTS_FOR_S)
            seen.doubted_until = now + seen.doubts
        right = right and now >= seen.doubted_until
        seen.regained = right and was is False
        if right != was:
            self._arrived = True
        self._right[window.id] = right
        if right:
            seen.given = None
        elif seen.given is None or image.tobytes() != seen.given.tobytes():
            seen.given, self._arrived = image, True
            seen.changed = time.monotonic()
        if self._arrived:
            self._stirred.set()

    def _shown(self, window: DeskWindow) -> Image.Image | None:
        seen = self._seen[window.id]
        right = self._right.get(window.id, True)
        return seen.drawn if right or seen.given is None else seen.given

    def _drawn(self, there: list[DeskWindow]) -> Image.Image:
        whole = Image.new("RGB", self._desk.size, BACKGROUND)
        for window in there:
            image = self._shown(window)
            if image is None:
                continue
            size = window.width, window.height
            whole.paste(
                image if image.size == size else image.resize(size, Image.BILINEAR),
                (window.x, window.y),
            )
        return whole


def _agree(
    given: Image.Image, before: Image.Image | None, after: Image.Image | None
) -> bool:
    """Whether a picture of the driver looks like what Windows drew around that time."""
    if before is None or after is None:
        return False
    small = (
        one.convert("L").resize((CELLS, CELLS), Image.BOX)
        for one in (given, before, after)
    )
    seen, *drawn = small
    low = ImageChops.subtract(ImageChops.darker(*drawn), seen)
    high = ImageChops.subtract(seen, ImageChops.lighter(*drawn))
    off = ImageChops.lighter(low, high).histogram()[CELL_DIFFERS:]
    return sum(off) <= CELLS * CELLS * MAY_DIFFER
