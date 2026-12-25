"""Do steps in the windows of one desk, and make one picture of them."""

import asyncio
import io
import os
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PIL import Image

from kohakuterrarium.computer.behind.hand.driver import Answer, Driver
from kohakuterrarium.computer.behind.hand.serving import HandError, UserWorksError
from kohakuterrarium.computer.macos.hand.desk import MacDesk
from kohakuterrarium.computer.macos.hand.keys import (
    OF_ALL_WINDOWS,
    OF_MACOS,
    split_keys,
    writes,
)
from kohakuterrarium.computer.macos.hand.names import names_in
from kohakuterrarium.computer.macos.hand.opening.opener import Opener, OpenError
from kohakuterrarium.computer.macos.hand.owners import Owners, Step
from kohakuterrarium.computer.macos.hand.sheets import sheet_alone
from kohakuterrarium.computer.macos.hand.sight import (
    BACKGROUND,
    OTHER,
    SHEET,
    DeskWindow,
)
from kohakuterrarium.computer.macos.hand.user import UserWatch
from kohakuterrarium.computer.macos.hand.writing import Writer
from kohakuterrarium.screen import effect
from kohakuterrarium.computer.shared.files import is_there
from kohakuterrarium.computer.sound.takes import SoundError, Takes

PNG_LEVEL = 1
# The user typed this short a time ago in a program whose keyboard the creature needs.
TYPES_S = 1.0
CLEAR_WITHIN_S, ASK_EVERY_S, OPENED_WITHIN_S = 1.5, 0.1, 8.0
# The pointer moved further than this between press and release: a drag.
STILL_POINTS = 4
LONGEST_DRAG_MS, MOST_STEPS, MOST_SCROLLED = 10_000, 200, 50
REFUSED = {
    "key": "this key did not reach the window; click where the keys are to go and press "
    "it again, or use a `menu` step, a button in the window, or a script",
    "type": "the text did not reach the window; click where it is to go first, or "
    "change the files of the program with a script",
    "scroll": "the mouse wheel does not reach this program in the background, or there "
    "is nothing more to scroll; use its scroll bar, or keys such as pagedown",
    "right": "the menu of the right mouse button would come up in front of the user; use "
    "a `menu` step, as the menu bar has most of the same commands, or a shortcut",
    "menu": "there is no such entry that can be chosen now; give the path as the menu "
    "bar has it, such as File > Save, or use the shortcut",
}
REFUSED_ELSE = (
    "this program does not take that in the background; try keys, a `menu` step or a "
    "script"
)
NOTHING_CHOSEN = (
    "the button of this panel cannot be pressed yet; choose a file or give a name first"
)
NOT_WRITTEN = "the text did not reach the field, which still says {said!r}"
NO_KEY = "no key of this keyboard writes {key}; a `type` step does"
DEAF_IN_BACKGROUND = (
    "Some programs hear no keys in the background; a `menu` step, a script or another "
    "screen to work on reaches them"
)
WITH_A_KEY = (
    "a key held while the mouse works does not reach a program in the background; use "
    "keys alone, such as shift+down to mark more, or a `menu` step"
)
OF_THE_SYSTEM = (
    "{keys} is a shortcut of macOS and not of one program, and would reach the user; "
    "use an `open` step or a script"
)
OF_THE_USER = (
    "{keys} reaches every window of the program, and the user has some open in it; "
    "close yours with cmd+w"
)
UNCLEAR = (
    "the program gave no answer, and nothing is seen to have changed; it may still "
    "have happened, so look before you do it again"
)
NOTHING_OPEN = (
    "no program is open here; an `open` step opens one, and computer_look with `window` "
    "shows one that the user has open"
)

Script = Callable[[str, str, float, Path, threading.Event], dict[str, Any]]
# The lines in a picture that lies at a point of the desk.
Read = Callable[[Image.Image, int, int], list[dict[str, Any]]]


class Hand:
    """One desk with its driver; ``answer`` does what one request asks for."""

    def __init__(
        self,
        desk: MacDesk,
        owners: Owners,
        user: UserWatch,
        driver: Driver,
        writer: Writer,
        opener: Opener,
        script: Script,
        read: Read,
        stop: threading.Event,
        takes: Takes,
    ) -> None:
        self._desk, self._owners, self._user = desk, owners, user
        self._driver, self._writer, self._opener = driver, writer, opener
        self._script, self._read = script, read
        self._stop = stop
        self._takes = takes
        self._folder = Path.cwd()
        # while KohakuTerrarium opens its browser: the step, and the windows before it
        self._opening: Step | None = None
        self._known: set[int] = set()
        # the window worked in last
        self._at_work: DeskWindow | None = None
        # the window clicked last, and those that were there at that moment
        self._chosen = 0
        self._there_then: set[int] = set()
        self._pressed: tuple[float, float, str] | None = None
        # by window: the last picture, and how many pixels a point has in it
        self._pictures: dict[int, Image.Image] = {}
        self._density: dict[int, float] = {}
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
            case "words":
                return {"words": await self._words(request.get("region"))}
            case "windows":
                return {"windows": self._listed()}
            case "others":
                return {"titles": [window.title for window in self._desk.others()]}
            case "show":
                return {"found": self._show(request["title"])}
            case "exists":
                path = self._folder / Path(request["path"]).expanduser()
                return {"exists": is_there(path, request.get("text", ""))}
            case "listen" | "listening" | "heard":
                try:
                    return await asyncio.to_thread(self._takes.answer, request)
                except SoundError as exc:
                    raise HandError(str(exc)) from None
            case "opening":
                self._opening = self._owners.begin(below=os.getppid())
                self._known = {window.id for window in self._desk.windows()}
                return {}
            case "opened":
                return {"window": await self._opened(request["came"])}
            case "let_go":
                self._pressed = None
                return {}
            case "step":
                self._at_work = None
                said = {"note": await self._looked_at(request["step"])}
                if self._at_work is not None:
                    said["window"] = _named(self._at_work)
                return said
        raise HandError(f"unknown request {request['op']!r}")

    async def _opened(self, came: bool) -> str:
        """The window that KohakuTerrarium itself opened here; empty without one, as
        when none ``came``."""
        until = time.monotonic() + (OPENED_WITHIN_S if came else 0)
        try:
            while True:
                for window in reversed(self._desk.windows()):
                    if window.title and window.id not in self._known:
                        self._choose(window)
                        return str(window.id)
                if time.monotonic() > until:
                    return ""
                await asyncio.sleep(ASK_EVERY_S)
        finally:
            self._owners.end(self._opening)

    def _show(self, title: str) -> dict[str, Any] | None:
        """Lay the window with ``title`` on top; one of the user's is taken in first."""
        for window in reversed(self._desk.windows()):
            if title.lower() in window.title.lower():
                self._choose(window)
                return _named(window)
        for theirs in self._desk.others():
            if title.lower() in theirs.title.lower():
                self._desk.take_in(theirs)
                there = {window.id: window for window in self._desk.windows()}
                if theirs.id not in there:
                    return None
                self._choose(there[theirs.id])
                return _named(there[theirs.id])
        return None

    async def _looked_at(self, step: dict[str, Any]) -> dict[str, Any] | None:
        """Do ``step``, and say when nothing is seen of what it typed or pressed."""
        seconds = effect.seconds_for(step)
        if not seconds:
            return await self._step(step)
        window, shape = self._active(), self._shape()
        before = await self._look(window, aside=True)
        await self._step(step)
        until = time.monotonic() + seconds
        while before is not None and self._shape() == shape:
            now = await self._look(window, aside=True)
            if now is None or effect.seen(step, before, now):
                return None
            if time.monotonic() > until:
                return {"text": f"{effect.unseen(step)['text']}. {DEAF_IN_BACKGROUND}"}
            await asyncio.sleep(effect.LOOK_EVERY_S)
        return None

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
            case "menu":
                path = [part.strip() for part in step["text"].split(">")]
                window = self._active()
                await self._act("menu", "invoke_menu", window, path=path)
            case "type":
                window = self._active()
                text = step["text"].replace("\r\n", "\n")
                self._begin_keys(window)
                field = self._desk.field_in_panel(window) if "\n" not in text else None
                with self._desk.acting_on(window):
                    if field is None:
                        said = await self._writer.type(window, text, step.get("ms", 0))
                    else:
                        said = await self._writer.fill(field, window, text)
                self._fresh.clear()
                if field is not None and not said.ok:
                    raise HandError(NOT_WRITTEN.format(said=field.text))
                if not said.ok:
                    raise HandError(_why("type", said) if said.refused else UNCLEAR)
            case "open":
                self._fresh.clear()
                try:
                    return await self._opener.open(step, self._folder)
                except OpenError as exc:
                    raise HandError(str(exc)) from None
            case "run":
                return await self._run(step)
            case other:
                raise HandError(f"this place has no step {other!r}")
        return None

    async def _run(self, step: dict[str, Any]) -> dict[str, Any]:
        self._fresh.clear()
        began = self._owners.begin(names=names_in(step["code"]))
        try:
            return await asyncio.to_thread(
                self._script,
                step.get("language", "bash"),
                step["code"],
                step["timeout"],
                self._folder,
                self._stop,
            )
        finally:
            self._owners.end(began)

    async def _click(self, step: dict[str, Any], button: str, count: int) -> None:
        if step.get("with"):
            raise HandError(WITH_A_KEY)
        x, y = self._point(step)
        window = self._at(x, y)
        self._choose(window)
        if button == "left" and await self._click_in_panel(window, x, y, count):
            return
        values = {**await self._point_in(window, x, y), "button": button}
        kind = "right" if button == "right" else "click"
        await self._act(kind, "click", window, **values, count=count)

    async def _click_in_panel(
        self, window: DeskWindow, x: float, y: float, count: int
    ) -> bool:
        self._begin(window)
        if not await asyncio.to_thread(self._desk.click_in_panel, window, x, y, count):
            return False
        self._fresh.clear()
        return True

    async def _release(self, step: dict[str, Any]) -> None:
        """A press and a release of the user are one click or one drag here."""
        pressed, self._pressed = self._pressed, None
        if pressed is None:
            return
        x, y = self._point(step, pressed[:2])
        if max(abs(x - pressed[0]), abs(y - pressed[1])) <= STILL_POINTS:
            await self._click({"x": pressed[0], "y": pressed[1]}, pressed[2], 1)
        else:
            await self._drag([pressed[:2], (x, y)], pressed[2], {})

    async def _drag(
        self, path: list[tuple[float, float]], button: str, step: dict[str, Any]
    ) -> None:
        if len(path) != 2:
            raise HandError(
                "in the background a drag goes straight from one point to one other; "
                "make each stretch a drag of its own"
            )
        if step.get("with"):
            raise HandError(WITH_A_KEY)
        start, end = path
        window = self._at(*start)
        self._choose(window)
        ms = min(LONGEST_DRAG_MS, round(step.get("ms", 500)))
        values = await self._point_in(window, *start, "from_")
        values |= await self._point_in(window, *end, "to_")
        steps = min(MOST_STEPS, max(2, ms // 16))
        values |= {"button": button, "duration_ms": ms, "steps": steps}
        await self._act("drag", "drag", window, **values)

    async def _scroll(self, step: dict[str, Any]) -> None:
        if step.get("with"):
            raise HandError(WITH_A_KEY)
        x, y = self._point(step, self._middle())
        window = self._at(x, y)
        at = await self._point_in(window, x, y)
        right, down = step.get("dx", 0), step.get("dy", 0)
        for amount, back, on in ((down, "up", "down"), (right, "left", "right")):
            direction, left = back if amount < 0 else on, abs(amount)
            while left > 0 and not self._stop.is_set():
                part = min(left, MOST_SCROLLED)
                left -= part
                way = {"direction": direction, "amount": part}
                await self._act("scroll", "scroll", window, **at, **way)

    async def _key(self, keys: str, count: int) -> None:
        held, key = split_keys(keys)
        if not key:
            raise HandError(f"{keys!r} has no key besides the ones that are held")
        together = frozenset((*held, key))
        if together in OF_MACOS:
            raise HandError(OF_THE_SYSTEM.format(keys=keys))
        for _ in range(count):
            if self._stop.is_set():
                raise HandError("stopped")
            window = self._active()
            if together in OF_ALL_WINDOWS and self._desk.holds_the_users(
                window.process
            ):
                raise HandError(OF_THE_USER.format(keys=keys))
            self._begin_keys(window)
            answered = None if held else self._desk.press_in_panel(window, key)
            if answered is False:
                raise HandError(NOTHING_CHOSEN)
            if answered:
                self._fresh.clear()
                continue
            if not writes(held, key):
                await self._press(window, held, key)
                continue
            async with self._writer.plain_letters(window.process):
                await self._press(window, held, key)

    async def _press(self, window: DeskWindow, held: list[str], key: str) -> None:
        found = self._writer.keys_for(held, key)
        if found is None:
            raise HandError(NO_KEY.format(key=key))
        held, key = found
        if held:
            await self._act("key", "hotkey", window, keys=[*held, key])
        else:
            await self._act("key", "press_key", window, key=key)

    def _begin(self, window: DeskWindow) -> None:
        if self._user.works_in(window.main, window.process):
            raise UserWorksError(window.title)
        self._at_work = window

    def _begin_keys(self, window: DeskWindow) -> None:
        """Wait with keys also while the user types in another window of the program,
        as a program has one keyboard for all."""
        self._begin(window)
        if self._user.types_beside(window.main, window.process, TYPES_S):
            raise UserWorksError(window.title)

    async def _act(self, kind: str, tool: str, window: DeskWindow, **values) -> None:
        self._begin(window)
        before = self._shape()
        shown = self._pictures.get(window.id) if window.id in self._fresh else None
        self._fresh.clear()
        with self._desk.acting_on(window):
            said = await self._driver.act(tool, window.process, window.id, **values)
        if said.ok:
            return
        if said.refused:
            raise HandError(_why(kind, said))
        if not await self._came_through(window, before, shown):
            raise HandError(UNCLEAR)

    async def _came_through(
        self, window: DeskWindow, before: list, shown: Image.Image | None
    ) -> bool:
        """Whether the screen shows that an action worked that the driver lost."""
        until = time.monotonic() + CLEAR_WITHIN_S
        while True:
            if self._shape() != before:
                return True
            if shown is not None:
                now = await self._look(window, aside=True)
                if now is not None and now.tobytes() != shown.tobytes():
                    return True
            if time.monotonic() > until:
                return False
            await asyncio.sleep(ASK_EVERY_S)

    def _shape(self) -> list:
        """What a window or dialog that opens or closes changes."""
        return sorted((window.id, window.title) for window in self._desk.windows())

    async def _words(self, region: list[int] | None) -> list[dict[str, Any]]:
        image = await self._image(region)
        left, top = region[:2] if region else (0, 0)
        return await asyncio.to_thread(self._read, image, left, top)

    async def _png(self, region: list[int] | None) -> bytes:
        return await asyncio.to_thread(_packed, await self._image(region))

    async def _image(self, region: list[int] | None) -> Image.Image:
        image = Image.new("RGB", self._desk.size, BACKGROUND)
        there = self._desk.windows()
        for window in there:
            picture = await self._picture_of(window)
            if picture is not None:
                size = window.width, window.height
                if picture.size != size:
                    picture = await asyncio.to_thread(
                        picture.resize, size, Image.LANCZOS
                    )
                image.paste(picture, (window.x, window.y))
        ids = {window.id for window in there}
        self._pictures = {k: v for k, v in self._pictures.items() if k in ids}
        self._density = {k: v for k, v in self._density.items() if k in ids}
        if region:
            x, y, width, height = region
            image = image.crop((x, y, x + width, y + height))
        return image

    async def _picture_of(self, window: DeskWindow) -> Image.Image | None:
        """The window now; a program busy with its dialog gives none, and then the last
        one is still right."""
        picture = await self._look(window)
        if picture is not None:
            self._pictures[window.id] = picture
            self._fresh.add(window.id)
        return self._pictures.get(window.id)

    async def _look(
        self, window: DeskWindow, *, aside: bool = False
    ) -> Image.Image | None:
        """The window now. Points of an action count in what the driver took last."""
        picture = await self._driver.picture(window.process, window.id, aside=aside)
        if picture is not None and not aside:
            self._density[window.id] = picture.width * window.scale / window.width
        if picture is None or window.kind != SHEET:
            return picture
        main = next((w for w in self._desk.windows() if w.id == window.main), None)
        alone = await asyncio.to_thread(self._desk.picture, window)
        return sheet_alone(picture, alone, window, main)

    async def _point_in(
        self, window: DeskWindow, x: float, y: float, prefix: str = ""
    ) -> dict[str, float]:
        """A point of the desk in pixels of the window, as the driver counts them."""
        if window.id not in self._density:
            await self._picture_of(window)
        pixels = self._density.get(window.id, 1.0)
        inner_x, inner_y = window.inside(x, y)
        return {f"{prefix}x": inner_x * pixels, f"{prefix}y": inner_y * pixels}

    def _listed(self) -> list[dict[str, Any]]:
        """Windows with a title; menus and hints have none."""
        there = self._desk.windows()
        active = self._active_of(there)
        return [
            {
                "id": str(window.id),
                "title": window.title,
                **{"x": window.x, "y": window.y},
                **{"width": window.width, "height": window.height},
                "active": active is not None and window.id == active.id,
                "users": window.users,
            }
            for window in there
            if window.title
        ]

    def _choose(self, window: DeskWindow) -> None:
        self._chosen = window.id
        self._there_then = {there.id for there in self._desk.windows()}
        self._desk.raise_up(window)

    def _active(self) -> DeskWindow:
        """The window that gets the keys."""
        window = self._active_of(self._desk.windows())
        if window is None:
            raise HandError(NOTHING_OPEN)
        return window

    def _active_of(self, windows: list[DeskWindow]) -> DeskWindow | None:
        """The newest since the last click, else the clicked one, else the top one."""
        listening = [window for window in windows if window.kind != OTHER]
        new = [window for window in listening if window.id not in self._there_then]
        clicked = [window for window in listening if window.id == self._chosen]
        return next(reversed(new or clicked or listening), None)

    def _at(self, x: float, y: float) -> DeskWindow:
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


def _named(window: DeskWindow) -> dict[str, Any]:
    return {"title": window.title, "users": window.users}


def _why(kind: str, said: Answer) -> str:
    told = REFUSED.get(kind, REFUSED_ELSE)
    return f"{told} (the driver says: {said.text})" if said.text else told


def _packed(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, "PNG", compress_level=PNG_LEVEL)
    return out.getvalue()
