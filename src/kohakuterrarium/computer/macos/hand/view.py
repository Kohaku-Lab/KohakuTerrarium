"""The live picture of a desk for the people who watch it."""

import asyncio
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from PIL import Image

from kohakuterrarium.computer.macos.hand.sight import BACKGROUND, DeskWindow
from kohakuterrarium.computer.shared.picture import for_a_person

# The window on top is asked for so often while it changes or a step is done, and when
# nothing moves; the others seldom.
MOVING_EVERY_S, STILL_EVERY_S, BEHIND_EVERY_S = 0.1, 0.5, 2.0
MOVES_FOR_S = 2.0
REST_AFTER_S = 10.0


@dataclass
class _Seen:
    image: Image.Image | None = None
    asked: float = float("-inf")
    changed: float = float("-inf")


class DeskView:
    """Looks at the desk only while somebody waits for a picture.

    macOS gives a picture of one covered window at a time, so each look asks for those
    whose time has come. Every look that finds something new has a number: several
    people may watch, and each names the number it has seen.
    """

    def __init__(self, desk, driver) -> None:
        self._desk, self._driver = desk, driver
        self._seen: dict[int, _Seen] = {}
        self._places: list[tuple[int, ...]] = []
        self._image: Image.Image | None = None
        self._number = 0
        self._looking = asyncio.Lock()
        self._stepped_on = float("-inf")
        self._stirred = asyncio.Event()
        self._watching = 0
        self._resting: asyncio.TimerHandle | None = None

    @contextmanager
    def beside(self, request: dict[str, Any]) -> Iterator[None]:
        """While a request is done; around a step it looks at once, and closely."""
        step = request["op"] == "step"
        if step:
            self._stir()
        try:
            yield
        finally:
            if step:
                self._stir()

    async def answer(self, request: dict[str, Any]) -> dict[str, Any]:
        """The newest look, once it is not the one the viewer has ``seen``."""
        fit = tuple(request["fit"]) if request["fit"] else None
        self._watching += 1
        if self._resting is not None:
            self._resting.cancel()
        try:
            number, image = await self._next(request["seen"], request["wait"])
        finally:
            self._watching -= 1
            if not self._watching:
                loop = asyncio.get_running_loop()
                self._resting = loop.call_later(REST_AFTER_S, self._rest)
        data = None
        if image is not None:
            data = await asyncio.to_thread(for_a_person, image, fit, request["quality"])
        return {"number": number, "data": data, "slow": True}

    def _stir(self) -> None:
        self._stepped_on = time.monotonic()
        self._stirred.set()

    def _rest(self) -> None:
        """Keep no pictures of windows that nobody watches."""
        self._seen, self._image = {}, None

    async def _next(self, seen: int, wait: float) -> tuple[int, Image.Image | None]:
        until = time.monotonic() + wait
        while True:
            self._stirred.clear()
            async with self._looking:
                await self._look()
                number, image = self._number, self._image
            now = time.monotonic()
            if number != seen:
                return number, image
            if now >= until:
                return number, None
            pause = min(self._due(), until) - now
            try:
                await asyncio.wait_for(self._stirred.wait(), max(0.01, pause))
            except asyncio.TimeoutError:
                pass

    async def _look(self) -> None:
        there = await asyncio.to_thread(self._desk.windows)
        places = [(w.id, w.x, w.y, w.width, w.height) for w in there]
        ids = [window.id for window in there]
        self._seen = {number: self._seen.get(number) or _Seen() for number in ids}
        changed = places != self._places or self._image is None
        for window in there:
            if time.monotonic() >= self._due_of(window.id, ids[-1]):
                changed |= await self._ask(window)
        if changed:
            self._image = await asyncio.to_thread(self._drawn, there)
            self._places = places
            self._number += 1

    async def _ask(self, window: DeskWindow) -> bool:
        """Get a new picture of one window; whether it looks different."""
        seen = self._seen[window.id]
        seen.asked = time.monotonic()
        image = await self._driver.picture(window.process, window.id, aside=True)
        if image is None:
            return False
        size = window.width, window.height
        if image.size != size:
            image = await asyncio.to_thread(
                image.resize, size, Image.BILINEAR, reducing_gap=2.0
            )
        if seen.image is not None and seen.image.tobytes() == image.tobytes():
            return False
        seen.image, seen.changed = image, time.monotonic()
        return True

    def _due(self) -> float:
        top = next(reversed(self._seen), 0)
        now = time.monotonic()
        due = (self._due_of(window, top) for window in self._seen)
        return min(due, default=now + STILL_EVERY_S)

    def _due_of(self, window: int, top: int) -> float:
        seen = self._seen[window]
        if seen.asked < self._stepped_on:
            return seen.asked + MOVING_EVERY_S
        moving = time.monotonic() - max(seen.changed, self._stepped_on) < MOVES_FOR_S
        if window == top:
            return seen.asked + (MOVING_EVERY_S if moving else STILL_EVERY_S)
        return seen.asked + BEHIND_EVERY_S

    def _drawn(self, there: list[DeskWindow]) -> Image.Image:
        whole = Image.new("RGB", self._desk.size, BACKGROUND)
        for window in there:
            image = self._seen[window.id].image
            if image is not None:
                whole.paste(image, (window.x, window.y))
        return whole
