"""The live picture of a desk for the people who watch it."""

import asyncio
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from PIL import Image

from kohakuterrarium.computer.shared.picture import for_a_person
from kohakuterrarium.computer.windows.hand.desk import DeskWindow
from kohakuterrarium.computer.windows.hand.hand import BACKGROUND

# How often it looks while something moves, and on a desk that stands still.
MOVING_EVERY_S, STILL_EVERY_S = 1 / 30, 0.25
MOVES_FOR_S = 2.0
# The driver is slow; it is asked for windows that Windows gives no picture of.
DRIVER_EVERY_S = 1.0
REST_AFTER_S = 10.0


@dataclass
class _Seen:
    """How a window looked last, and when the driver was asked for that."""

    image: Image.Image | None = None
    asked: float = 0.0
    by_driver: bool = False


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
        self._watching = 0
        self._resting: asyncio.TimerHandle | None = None
        # whether a request runs that may need the driver, which does one thing at a time
        self._busy = False

    @contextmanager
    def beside(self, step: bool) -> Iterator[None]:
        """While a request is done; around a ``step`` it looks at once, and closely."""
        self._busy = True
        if step:
            self._stir()
        try:
            yield
        finally:
            self._busy = False
            if step:
                self._stir()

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
        for window in there:
            changed |= await self._ask_driver(window)
        places = [(w.id, w.x, w.y, w.width, w.height) for w in there]
        if self._image is None or changed or places != self._places:
            self._places = places
            self._image = await asyncio.to_thread(self._drawn, there)
            self._number += 1
            if changed:
                self._moved = time.monotonic()

    def _print_all(self, there: list[DeskWindow], frames: dict[int, Any]) -> bool:
        """Look at every window; whether one looks different."""
        for gone in self._prints.keys() - frames.keys():
            self._prints.pop(gone).free()
            self._seen.pop(gone, None)
        changed = False
        for window in there:
            if window.id not in self._prints:
                self._prints[window.id] = self._make_print(window.id)
                self._seen[window.id] = _Seen()
            differs, image = self._prints[window.id].take(frames[window.id])
            seen = self._seen[window.id]
            if differs:
                seen.by_driver = image is None
            if image is not None:
                seen.image = image
                changed = True
        return changed

    async def _ask_driver(self, window: DeskWindow) -> bool:
        seen, now = self._seen[window.id], time.monotonic()
        if not seen.by_driver or self._busy or now - seen.asked < DRIVER_EVERY_S:
            return False
        seen.asked = now
        image = await self._driver.picture(window.process, window.id)
        if image is None:
            return False
        same = seen.image is not None and image.tobytes() == seen.image.tobytes()
        seen.image = image
        return not same

    def _drawn(self, there: list[DeskWindow]) -> Image.Image:
        whole = Image.new("RGB", self._desk.size, BACKGROUND)
        for window in there:
            image = self._seen[window.id].image
            if image is None:
                continue
            size = window.width, window.height
            whole.paste(
                image if image.size == size else image.resize(size, Image.BILINEAR),
                (window.x, window.y),
            )
        return whole
