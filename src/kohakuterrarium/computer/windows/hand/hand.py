"""Do steps in the windows of one desk, and make one picture of them."""

import asyncio
import io
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PIL import Image

from kohakuterrarium.computer.windows.hand.desk import OwnDesk, OwnWindow
from kohakuterrarium.computer.windows.hand.driver import Answer, Driver

BACKGROUND = (38, 36, 34)
PNG_LEVEL = 1
SCRIPT_S = 60.0
CLEAR_WITHIN_S, ASK_EVERY_S = 1.5, 0.1
# The pointer moved further than this between press and release: a drag.
STILL_PIXELS = 4
MODIFIERS = {
    **{"ctrl": "ctrl", "control": "ctrl", "shift": "shift", "alt": "alt"},
    **{"option": "alt", "win": "win", "super": "win", "meta": "win", "cmd": "win"},
}
KEYS = {
    **{"enter": "return", "esc": "escape", "del": "delete", "page_up": "pageup"},
    **{"page_down": "pagedown", "arrowup": "up", "arrowdown": "down"},
    **{"arrowleft": "left", "arrowright": "right"},
}
REFUSED = {
    "key": "a shortcut with Ctrl, Alt, Shift or Win does not reach this program in "
    "the background; use a button in its window, or a script",
    "scroll": "this program does not take the mouse wheel in the background; use its "
    "scroll bar, or keys such as pagedown",
}
REFUSED_ELSE = "this program does not take that in the background"
UNCLEAR = (
    "the program gave no answer, and nothing is seen to have changed; it may still "
    "have happened, so look before you do it again"
)

Script = Callable[[str, str, float, Path, threading.Event], dict[str, Any]]


class HandError(Exception):
    """Something the desk cannot do; the text says what."""


class Hand:
    """One desk with its driver; ``answer`` does what one request asks for."""

    def __init__(
        self, desk: OwnDesk, driver: Driver, script: Script, stop: threading.Event
    ) -> None:
        self._desk = desk
        self._driver = driver
        self._script = script
        self._stop = stop
        self._folder = Path.cwd()
        # the window clicked last, and those that were there at that moment
        self._chosen = 0
        self._there_then: set[int] = set()
        self._pressed: tuple[float, float, str] | None = None
        self._pictures: dict[int, Image.Image] = {}
        # windows whose picture is not older than the last thing that was done
        self._fresh: set[int] = set()

    async def answer(self, request: dict[str, Any]) -> dict[str, Any]:
        match request["op"]:
            case "ready":
                return {}
            case "size":
                return dict(zip(("width", "height"), self._desk.size))
            case "picture":
                return {"data": await self._png(request.get("region"))}
            case "windows":
                return {"windows": self._listed()}
            case "exists":
                return {"exists": (self._folder / request["path"]).exists()}
            case "let_go":
                self._pressed = None
                return {}
            case "step":
                return {"note": await self._step(request["step"])}
        raise HandError(f"unknown request {request['op']!r}")

    async def _step(self, step: dict[str, Any]) -> dict[str, Any] | None:
        button = step.get("button", "left")
        match step["do"]:
            case "click":
                await self._click(step, button, step.get("count", 1))
            case "down":
                self._pressed = (*self._point(step), button)
            case "up":
                await self._release(step)
            case "move":
                pass
            case "drag":
                await self._drag(step["path"], button, step)
            case "scroll":
                await self._scroll(step)
            case "key":
                await self._key(step["keys"], step.get("count", 1))
            case "type":
                window = self._active()
                pace = min(200, round(step.get("ms", 0)))
                text = step["text"].replace("\r\n", "\n")
                values = {"text": text, "literal": True, "delay_ms": pace}
                await self._act("type", "type_text", window, **values)
            case "run":
                self._fresh.clear()
                return await asyncio.to_thread(
                    self._script,
                    step.get("language", "bash"),
                    step["code"],
                    step.get("timeout", SCRIPT_S),
                    self._folder,
                    self._stop,
                )
            case other:
                raise HandError(f"this place has no step {other!r}")
        return None

    async def _click(self, step: dict[str, Any], button: str, count: int) -> None:
        x, y = self._point(step)
        window = self._at(x, y)
        values: dict[str, Any] = {"x": x - window.x, "y": y - window.y}
        values |= {"button": button, "count": count}
        if step.get("with"):
            values["modifier"] = _split(step["with"])[0]
        self._choose(window)
        await self._act("click", "click", window, **values)

    async def _release(self, step: dict[str, Any]) -> None:
        """A press and a release of the user are one click or one drag here."""
        pressed, self._pressed = self._pressed, None
        if pressed is None:
            return
        x, y = self._point(step, pressed[:2])
        if max(abs(x - pressed[0]), abs(y - pressed[1])) <= STILL_PIXELS:
            await self._click({"x": pressed[0], "y": pressed[1]}, pressed[2], 1)
        else:
            await self._drag([pressed[:2], (x, y)], pressed[2], {})

    async def _drag(self, path, button: str, step: dict[str, Any]) -> None:
        if len(path) != 2:
            raise HandError(
                "in the background a drag goes straight from one point to one other; "
                "make each stretch a drag of its own"
            )
        (x1, y1), (x2, y2) = path
        window = self._at(x1, y1)
        ms = round(step.get("ms", 500))
        values: dict[str, Any] = {"from_x": x1 - window.x, "from_y": y1 - window.y}
        values |= {"to_x": x2 - window.x, "to_y": y2 - window.y, "button": button}
        values |= {"duration_ms": ms, "steps": min(200, max(2, ms // 16))}
        if step.get("with"):
            values["modifier"] = _split(step["with"])[0]
        self._choose(window)
        await self._act("drag", "drag", window, **values)

    async def _scroll(self, step: dict[str, Any]) -> None:
        x, y = self._point(step, self._middle())
        window = self._at(x, y)
        at = {"x": x - window.x, "y": y - window.y}
        for amount, back, on in (
            (step.get("dy", 0), "up", "down"),
            (step.get("dx", 0), "left", "right"),
        ):
            if amount:
                direction = back if amount < 0 else on
                values = {**at, "direction": direction, "amount": abs(amount)}
                await self._act("scroll", "scroll", window, **values)

    async def _key(self, keys: str, count: int) -> None:
        held, key = _split(keys)
        if not key:
            raise HandError(f"{keys!r} has no key besides the ones that are held")
        values: dict[str, Any] = {"key": key}
        if held:
            values["modifiers"] = held
        for _ in range(count):
            if self._stop.is_set():
                raise HandError("stopped")
            await self._act("key", "press_key", self._active(), **values)

    async def _act(self, kind: str, tool: str, window: OwnWindow, **values) -> None:
        before = self._shape()
        shown = self._pictures.get(window.id) if window.id in self._fresh else None
        self._fresh.clear()
        said = await self._driver.act(tool, window.process, window.id, **values)
        if said.ok:
            return
        if said.refused:
            raise HandError(_why(kind, said))
        if not await self._came_through(window, before, shown):
            raise HandError(UNCLEAR)

    async def _came_through(
        self, window: OwnWindow, before: list, shown: Image.Image | None
    ) -> bool:
        """Whether the screen shows that an action worked that the driver lost."""
        until = asyncio.get_running_loop().time() + CLEAR_WITHIN_S
        while True:
            if self._shape() != before:
                return True
            if shown is not None:
                now = await self._driver.picture(window.process, window.id)
                if now is not None and now.tobytes() != shown.tobytes():
                    return True
            if asyncio.get_running_loop().time() > until:
                return False
            await asyncio.sleep(ASK_EVERY_S)

    def _shape(self) -> list:
        """What a dialog that opens or closes changes: windows, titles, who listens."""
        return sorted((w.id, w.title, w.enabled) for w in self._desk.windows())

    async def _png(self, region: list[int] | None) -> bytes:
        image = Image.new("RGB", self._desk.size, BACKGROUND)
        there = self._desk.windows()
        for window in there:
            picture = await self._driver.picture(window.process, window.id)
            if picture is not None:
                self._pictures[window.id] = picture
                self._fresh.add(window.id)
            # a program busy with its dialog gives none; the last one is still right
            picture = picture or self._pictures.get(window.id)
            if picture is not None:
                image.paste(picture, (window.x, window.y))
        ids = {window.id for window in there}
        self._pictures = {k: v for k, v in self._pictures.items() if k in ids}
        if region:
            x, y, width, height = region
            image = image.crop((x, y, x + width, y + height))
        return await asyncio.to_thread(_packed, image)

    def _listed(self) -> list[dict[str, Any]]:
        """Windows with a title; lists and hints that drop down have none."""
        active = self._active_of(self._desk.windows())
        return [
            {
                "id": str(window.id),
                "title": window.title,
                **{"x": window.x, "y": window.y},
                **{"width": window.width, "height": window.height},
                "active": active is not None and window.id == active.id,
            }
            for window in self._desk.windows()
            if window.title
        ]

    def _choose(self, window: OwnWindow) -> None:
        self._chosen = window.id
        self._there_then = {there.id for there in self._desk.windows()}
        self._desk.raise_up(window.id)

    def _active(self) -> OwnWindow:
        """The window that gets the keys."""
        window = self._active_of(self._desk.windows())
        if window is None:
            raise HandError(NOTHING_OPEN)
        return window

    def _active_of(self, windows: list[OwnWindow]) -> OwnWindow | None:
        """The newest since the last click, else the clicked one, else the top one."""
        listening = [window for window in windows if window.title and window.enabled]
        new = [window for window in listening if window.id not in self._there_then]
        clicked = [window for window in listening if window.id == self._chosen]
        return next(reversed(new or clicked or listening), None)

    def _at(self, x: float, y: float) -> OwnWindow:
        windows = self._desk.windows()
        for window in reversed(windows):
            if window.holds(x, y):
                return window
        if not windows:
            raise HandError(NOTHING_OPEN)
        raise HandError(f"there is no window at ({x:g}, {y:g})")

    def _middle(self) -> tuple[float, float]:
        window = self._active()
        return window.x + window.width / 2, window.y + window.height / 2

    def _point(
        self, step: dict[str, Any], otherwise: tuple[float, float] | None = None
    ) -> tuple[float, float]:
        if "x" in step:
            return step["x"], step["y"]
        if otherwise is None:
            raise HandError("this place has no pointer that stays; give x and y")
        return otherwise


NOTHING_OPEN = (
    "no program is open here; a `run` step opens one, and only programs that are "
    "opened there can be used"
)


def _why(kind: str, said: Answer) -> str:
    return f"{REFUSED.get(kind, REFUSED_ELSE)} (the driver says: {said.text})"


def _split(keys: str) -> tuple[list[str], str]:
    """``ctrl+shift+s`` as the held keys and the one that is pressed."""
    held, pressed = [], ""
    for name in keys.lower().replace("++", "+plus").split("+"):
        name = name.strip()
        if name in MODIFIERS:
            held.append(MODIFIERS[name])
        elif name:
            pressed = KEYS.get(name, name)
    return held, pressed


def _packed(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, "PNG", compress_level=PNG_LEVEL)
    return out.getvalue()
