"""The page a window of such a program shows, driven without its window in front."""

import asyncio
from collections.abc import Sequence
from typing import Any

from kohakuterrarium.computer.shared.signs import SPACELESS
from kohakuterrarium.computer.windows.hand.entrance.keys import HELD, key_event
from kohakuterrarium.computer.windows.hand.entrance.pipe import (
    Entrance,
    EntranceError,
    EntranceSlowError,
)
from kohakuterrarium.computer.windows.hand.entrance.text import (
    MOST_PIECES,
    PIECES,
    Piece,
)

NOTCH = 100
# A page can answer late that it scrolled, though it did.
WHEEL_S = 2.0
_PIECES = f"({PIECES.replace('SPACELESS', SPACELESS)})({MOST_PIECES})"
_BUTTONS = {"left": 1, "right": 2, "middle": 4}

Point = tuple[float, float]


class Page:
    """Points are parts of its width and height, from 0 to 1."""

    def __init__(self, entrance: Entrance, session: str) -> None:
        self._entrance = entrance
        self._session = session

    @classmethod
    async def of(cls, entrance: Entrance, target: str) -> "Page":
        said = await entrance.ask(
            "Target.attachToTarget", targetId=target, flatten=True
        )
        page = cls(entrance, said["sessionId"])
        # a page that is not in front believes that nobody types
        await page._ask("Emulation.setFocusEmulationEnabled", enabled=True)
        return page

    async def click(
        self, at: Point, button: str = "left", count: int = 1, held: Sequence[str] = ()
    ) -> None:
        x, y = await self._there(at)
        await self._mouse("mouseMoved", x, y, held)
        for number in range(1, count + 1):
            more = {"button": button, "clickCount": number}
            await self._mouse(
                "mousePressed", x, y, held, buttons=_BUTTONS[button], **more
            )
            await self._mouse("mouseReleased", x, y, held, **more)

    async def drag(
        self,
        start: Point,
        end: Point,
        button: str,
        held: Sequence[str],
        ms: float,
        steps: int,
    ) -> None:
        (x1, y1), (x2, y2) = await self._there(start), await self._there(end)
        down = {"button": button, "buttons": _BUTTONS[button]}
        await self._mouse("mouseMoved", x1, y1, held)
        await self._mouse("mousePressed", x1, y1, held, clickCount=1, **down)
        try:
            for step in range(1, steps + 1):
                part = step / steps
                await asyncio.sleep(ms / 1000 / steps)
                x, y = x1 + (x2 - x1) * part, y1 + (y2 - y1) * part
                await self._mouse("mouseMoved", x, y, held, **down)
        finally:
            await self._mouse(
                "mouseReleased", x2, y2, held, button=button, clickCount=1
            )

    async def scroll(self, at: Point, right: float, down: float) -> None:
        x, y = await self._there(at)
        moved = {"deltaX": right * NOTCH, "deltaY": down * NOTCH}
        try:
            await self._mouse("mouseWheel", x, y, (), wait=WHEEL_S, **moved)
        except EntranceSlowError:
            pass

    async def press(self, held: list[str], key: str) -> None:
        if (event := key_event(held, key)) is None:
            raise EntranceError(f"there is no key {key!r}")
        kind = "keyDown" if "text" in event else "rawKeyDown"
        await self._ask("Input.dispatchKeyEvent", type=kind, **event)
        event.pop("text", None)
        await self._ask("Input.dispatchKeyEvent", type="keyUp", **event)

    async def type(self, text: str, ms: float) -> None:
        for number, line in enumerate(text.split("\n")):
            if number:
                await self.press([], "return")
            for part in line if ms else [line]:
                if part:
                    await self._ask("Input.insertText", text=part)
                    await asyncio.sleep(ms / 1000)

    async def pieces(self) -> list[Piece]:
        """The words that can be seen, with their boxes as shares of the page."""
        said = await self._ask(
            "Runtime.evaluate", expression=_PIECES, returnByValue=True
        )
        return [tuple(piece) for piece in said["result"].get("value") or []]

    async def _there(self, at: Point) -> Point:
        said = await self._ask(
            "Runtime.evaluate",
            expression="[innerWidth, innerHeight]",
            returnByValue=True,
        )
        width, height = said["result"]["value"]
        return at[0] * width, at[1] * height

    async def _mouse(
        self, kind: str, x: float, y: float, held: Sequence[str], **more: Any
    ) -> None:
        bits = sum(HELD[one] for one in set(held))
        await self._ask(
            "Input.dispatchMouseEvent", type=kind, x=x, y=y, modifiers=bits, **more
        )

    async def _ask(self, method: str, **values: Any) -> dict[str, Any]:
        return await self._entrance.ask(method, self._session, **values)
