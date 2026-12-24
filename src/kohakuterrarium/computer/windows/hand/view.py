"""The live picture of a desk for the people who watch it."""

import asyncio
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from PIL import Image, ImageChops

from kohakuterrarium.computer.shared.picture import for_a_person
from kohakuterrarium.computer.windows.hand.desk import DeskWindow
from kohakuterrarium.computer.windows.hand.hand import BACKGROUND

# How often it looks while something moves, and on a desk that stands still.
MOVING_EVERY_S, STILL_EVERY_S = 1 / 30, 0.25
MOVES_FOR_S = 2.0
# The driver is slow but always right. It is asked now and then whether what Windows
# draws is right, and for the picture of a window that Windows does not draw right.
CHECK_EVERY_S = 5.0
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


class DeskView:
    """Looks at the desk only while somebody waits for a picture.

    Every look that finds something new has a number. Several people may watch: each
    names the number it has seen, so all get the changes from the same looks.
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
        self._moved = 0.0
        self._stirred = asyncio.Event()
        # by window: whether what Windows draws of it is what the driver sees
        self._right: dict[int, bool] = {}
        self._asking: asyncio.Task | None = None
        # whether the driver gave something new since the last look
        self._arrived = False
        # when what a step did can be seen, and is compared
        self._stepped = 0.0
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
                self._stepped = time.monotonic() + SETTLED_S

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
        return {"number": number, "data": data}

    def _stir(self) -> None:
        self._moved = time.monotonic()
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
            began = time.monotonic()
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
            moving = now - self._moved < MOVES_FOR_S
            pause = began + (MOVING_EVERY_S if moving else STILL_EVERY_S) - now
            try:
                await asyncio.wait_for(
                    self._stirred.wait(), max(0.001, min(pause, until - now))
                )
            except asyncio.TimeoutError:
                pass

    async def _look(self) -> None:
        there = self._desk.windows()
        frames = {window.id: self._api.frame(window.id) for window in there}
        changed = await asyncio.to_thread(self._print_all, there, frames)
        await self._ask_where_due(there)
        changed, self._arrived = changed or self._arrived, False
        places = [(w.id, w.x, w.y, w.width, w.height) for w in there]
        if self._image is None or changed or places != self._places:
            self._places = places
            self._image = await asyncio.to_thread(self._drawn, there)
            self._number += 1
            if changed:
                self._moved = time.monotonic()

    def _print_all(self, there: list[DeskWindow], frames: dict[int, Any]) -> bool:
        """Have Windows draw every window; whether one that is shown so looks different."""
        for gone in self._prints.keys() - frames.keys():
            self._prints.pop(gone).free()
            self._seen.pop(gone, None)
        self._right = {k: v for k, v in self._right.items() if k in frames}
        changed = False
        for window in there:
            if window.id not in self._prints:
                self._prints[window.id] = self._make_print(window.id)
                self._seen[window.id] = _Seen()
            differs, image = self._prints[window.id].take(frames[window.id])
            if differs:
                self._seen[window.id].drawn = image
                changed |= self._right.get(window.id, True)
        return changed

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
        now, asked = time.monotonic(), self._seen[window.id].asked
        if self._right.get(window.id):
            return now >= asked + CHECK_EVERY_S or asked < self._stepped <= now
        moving = now - self._moved < MOVES_FOR_S
        return now >= asked + (DRIVER_EVERY_S if moving else DRIVER_STILL_EVERY_S)

    async def _ask(self, window: DeskWindow) -> None:
        seen = self._seen[window.id]
        seen.asked, before = time.monotonic(), seen.drawn
        image = await self._driver.picture(window.process, window.id)
        if image is None or self._seen.get(window.id) is not seen:
            return
        right = _agree(image, before, seen.drawn)
        if right != self._right.get(window.id):
            self._arrived = True
        self._right[window.id] = right
        if right:
            seen.given = None
        elif seen.given is None or image.tobytes() != seen.given.tobytes():
            seen.given, self._arrived = image, True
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
