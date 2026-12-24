"""Pictures of a Playwright page as it changes, and mouse and keyboard on it."""

import asyncio
import base64
import time
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

# Chromium holds this many pictures back before it leaves out new ones for good.
HELD_BACK = 2
# When it may have left one out, and none came after this long, the page is asked anew.
DOUBT_S = 0.05
FIRST_PICTURE_S = 1.0
DOUBLE_CLICK_S = 0.5
DOUBLE_CLICK_PX = 5
NOTCH_PX = 100
# A longer text arrives at once, as when it is pasted.
KEY_BY_KEY = 20


class PageCast:
    """The screencast of one page: a picture whenever something was drawn.

    ``run`` does a call and turns its errors into those of a driver.
    """

    def __init__(
        self, cdp: Any, run: Callable[[Callable[[], Awaitable[Any]]], Awaitable[Any]]
    ) -> None:
        self._cdp = cdp
        self._run = run
        self._waiting: list[dict[str, Any]] = []
        self._came = asyncio.Event()
        self._on = False
        self._look: tuple[tuple[int, int] | None, int] = (None, 0)
        self._open = 0
        self._doubt = False
        cdp.on("Page.screencastFrame", self._take)

    @property
    def quality(self) -> int:
        return self._look[1]

    def _take(self, frame: dict[str, Any]) -> None:
        self._waiting.append(frame)
        self._open += 1
        self._doubt = self._doubt or self._open >= HELD_BACK
        self._came.set()

    async def start(self, fit: tuple[int, int] | None, quality: int) -> bytes | None:
        """The page as it is now; from here on pictures come in this size and quality."""
        await self._halt()
        self._look = fit, quality
        size = {"maxWidth": fit[0], "maxHeight": fit[1]} if fit else {}
        self._on = True
        how = {"format": "jpeg", "quality": quality, **size}
        await self._send("Page.startScreencast", how)
        return await self.next(FIRST_PICTURE_S)

    async def next(self, wait: float) -> bytes | None:
        """The newest picture, once there is one within ``wait`` seconds."""
        if not self._waiting:
            try:
                await asyncio.wait_for(
                    self._came.wait(), min(wait, DOUBT_S) if self._doubt else wait
                )
            except asyncio.TimeoutError:
                return await self.start(*self._look) if self._doubt else None
        if len(self._waiting) >= HELD_BACK:
            return await self.start(*self._look)
        frames, self._waiting = self._waiting, []
        self._came.clear()
        for frame in frames:
            await self._send(
                "Page.screencastFrameAck", {"sessionId": frame["sessionId"]}
            )
            self._open = max(0, self._open - 1)
        return base64.b64decode(frames[-1]["data"])

    async def close(self) -> None:
        await self._halt()
        await self._run(self._cdp.detach)

    async def _send(self, method: str, how: dict[str, Any] | None = None) -> None:
        await self._run(lambda: self._cdp.send(method, how))

    async def _halt(self) -> None:
        if self._on:
            self._on = False
            await self._send("Page.stopScreencast")
        self._waiting = []
        self._open, self._doubt = 0, False
        self._came.clear()


class Chooser:
    """A page that waits for files of the user."""

    def __init__(
        self,
        chooser: Any,
        run: Callable[[Callable[[], Awaitable[Any]]], Awaitable[Any]],
    ) -> None:
        self._chooser = chooser
        self._run = run
        self.multiple = chooser.is_multiple()

    async def give(self, files: Sequence[str], timeout: float) -> None:
        await self._run(
            lambda: self._chooser.set_files(list(files), timeout=timeout * 1000)
        )


class Hand:
    """The user's mouse and keyboard on one page."""

    def __init__(self, page: Any) -> None:
        self._page = page
        self._pressed: str | None = None
        self._last: tuple[float, float, float, str] | None = None
        self._clicks = 0

    async def do(self, step: dict[str, Any]) -> None:
        mouse, keyboard = self._page.mouse, self._page.keyboard
        if "x" in step:
            await mouse.move(step["x"], step["y"])
        match step["do"]:
            case "down":
                await self._down(step)
            case "up":
                await self._up(step["button"])
            case "click":
                await self._down(step)
                await self._up(step["button"])
            case "scroll":
                await mouse.wheel(step["dx"] * NOTCH_PX, step["dy"] * NOTCH_PX)
            case "key":
                await keyboard.press(step["keys"])
            case "type" if len(step["text"]) <= KEY_BY_KEY:
                await keyboard.type(step["text"])
            case "type":
                await keyboard.insert_text(step["text"])

    async def let_go(self) -> None:
        if self._pressed is not None:
            await self._up(self._pressed)

    async def _down(self, step: dict[str, Any]) -> None:
        x, y, button, now = step["x"], step["y"], step["button"], time.monotonic()
        again = self._last is not None and (
            button == self._last[3]
            and now - self._last[0] < DOUBLE_CLICK_S
            and max(abs(x - self._last[1]), abs(y - self._last[2])) <= DOUBLE_CLICK_PX
        )
        self._clicks = self._clicks + 1 if again else 1
        self._last = now, x, y, button
        self._pressed = button
        await self._page.mouse.down(button=button, click_count=self._clicks)

    async def _up(self, button: str) -> None:
        self._pressed = None
        await self._page.mouse.up(button=button, click_count=max(1, self._clicks))
