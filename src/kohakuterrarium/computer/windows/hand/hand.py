"""Do steps in the windows of one desk, and make one picture of them."""

import asyncio
import io
import os
import threading
from collections.abc import Awaitable, Callable, Sequence
from functools import partial
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops

from kohakuterrarium.computer.behind.hand.driver import Answer, Driver
from kohakuterrarium.computer.behind.hand.serving import HandError, UserWorksError
from kohakuterrarium.computer.behind.hand.words import NO_WORDS
from kohakuterrarium.screen import effect
from kohakuterrarium.computer.shared.files import is_there
from kohakuterrarium.computer.sound.takes import SoundError, Takes
from kohakuterrarium.computer.windows.hand.api import Box
from kohakuterrarium.computer.windows.hand.desk.arrivals import Arrivals, Step
from kohakuterrarium.computer.windows.hand.desk.desk import WindowsDesk, DeskWindow
from kohakuterrarium.computer.windows.hand.entrance.entrances import Entrances
from kohakuterrarium.computer.windows.hand.entrance.page import Page
from kohakuterrarium.computer.windows.hand.entrance.pipe import (
    EntranceError,
    EntranceSlowError,
)
from kohakuterrarium.computer.windows.hand.entrance.text import (
    Piece,
    beside,
    lines_of,
)
from kohakuterrarium.computer.windows.hand.keys import split_keys
from kohakuterrarium.computer.windows.hand.menus import MenuError, Menus
from kohakuterrarium.computer.windows.hand.opening.opener import Opener, OpenError
from kohakuterrarium.computer.windows.hand.own.keyboard import Keyboard
from kohakuterrarium.computer.windows.hand.own.mouse import Mouse
from kohakuterrarium.computer.windows.hand.own.pointer import BorrowedPointer
from kohakuterrarium.computer.windows.hand.own.pages import ScrolledPages
from kohakuterrarium.computer.windows.hand.own.popups import Popups
from kohakuterrarium.computer.windows.hand.scrolling import Scrolling
from kohakuterrarium.computer.windows.hand.desk.user import UserWatch

BACKGROUND = (38, 36, 34)
PNG_LEVEL = 1
# The user typed this short a time ago: a key held for the creature could meet theirs.
TYPES_S = 1.0
CLEAR_WITHIN_S, SCROLLED_WITHIN_S, ASK_EVERY_S = 1.5, 0.4, 0.1
OPENED_WITHIN_S, LISTENS_WITHIN_S = 8.0, 0.3
# The pointer moved further than this between press and release: a drag.
STILL_PIXELS = 4
# Scrolling changes more of a picture than a caret that blinks.
SCROLLED_PIXELS = 40
REFUSED = {
    "key": "this key did not reach the window; click where the keys are to go and press "
    "it again, or use a button in the window, or a script",
    "type": "the text did not reach the window; click where it is to go first, or "
    "change the files of the program with a script",
    "scroll": "the mouse wheel does not reach this program in the background, or there "
    "is nothing more to scroll; use its scroll bar, or keys such as pagedown",
}
DEAF_IN_BACKGROUND = (
    "Some programs, such as Blender, hear no keys in the background; a script or "
    "another screen to work on reaches them"
)
OF_WINDOWS = (
    "a shortcut with the Windows key is for Windows and not for one program, and would "
    "reach the user; use an `open` step or a script"
)
REFUSED_ELSE = "this program does not take that in the background"
NOT_CLICKED = (
    "not clicked: this program does not hear a click on its buttons in the background; "
    "reach the button with its keys (tab, then space), or ask the user to press it"
)
NOT_DRAGGED = (
    "not dragged: this program does not hear a drag in the background; use its keys, or "
    "ask the user to do it"
)
NOBODY_LISTENS = (
    "nothing in this window takes keys now, so nothing was typed; click where the text "
    "is to go first, or use the buttons in the window"
)
UNCLEAR = (
    "the program gave no answer, and nothing is seen to have changed; it may still "
    "have happened, so look before you do it again"
)

Share = tuple[float, float]
Script = Callable[[str, str, float, Path, threading.Event], dict[str, Any]]
# The lines in a picture that lies at a point of the desk.
Read = Callable[[Image.Image, int, int], list[dict[str, Any]]]


class Hand:
    """One desk with its driver; ``answer`` does what one request asks for."""

    def __init__(
        self,
        desk: WindowsDesk,
        user: UserWatch,
        driver: Driver,
        script: Script,
        stop: threading.Event,
        arrivals: Arrivals,
        read: Read | None = None,
        *,
        menus: Menus,
        scrolling: Scrolling,
        keyboard: Keyboard,
        mouse: Mouse,
        pointer: BorrowedPointer,
        popups: Popups,
        pages: ScrolledPages,
        entrances: Entrances,
        opener: Opener,
        takes: Takes,
    ) -> None:
        self._desk = desk
        self._arrivals = arrivals
        self._user = user
        self._driver = driver
        self._script = script
        self._stop = stop
        self._read = read
        self._menus = menus
        self._scrolling = scrolling
        self._keyboard = keyboard
        self._mouse = mouse
        self._pointer = pointer
        self._popups = popups
        self._pages = pages
        # menus and lists that the driver does not show
        self._dropped: set[int] = set()
        self._entrances = entrances
        self._opener = opener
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
            case "words":
                return {"words": await self._words(request.get("region"))}
            case "windows":
                return {"windows": self._listed()}
            case "others":
                return {"titles": [title for _, title in self._desk.others()]}
            case "show":
                return {"found": self._show(request["title"])}
            case "exists":
                path = self._folder / request["path"]
                return {"exists": is_there(path, request.get("text", ""))}
            case "listen" | "listening" | "heard":
                try:
                    return await asyncio.to_thread(self._takes.answer, request)
                except SoundError as exc:
                    raise HandError(str(exc)) from None
            case "opening":
                self._opening = self._arrivals.begin(of=os.getppid())
                self._known = {window.id for window in self._desk.windows()}
                return {}
            case "opened":
                return {"window": await self._opened(request["came"])}
            case "let_go":
                self._pressed = None
                return {}
            case "step":
                self._at_work = None
                while not self._desk.is_whole():
                    await asyncio.sleep(effect.LOOK_EVERY_S)
                said = {"note": await self._looked_at(request["step"])}
                if self._at_work is not None:
                    said["window"] = _named(self._at_work)
                return said
        raise HandError(f"unknown request {request['op']!r}")

    async def _opened(self, came: bool) -> str:
        """The window that KohakuTerrarium itself opened here; empty without one, as
        when none ``came``."""
        until = asyncio.get_running_loop().time() + (OPENED_WITHIN_S if came else 0)
        try:
            while True:
                for window in reversed(self._desk.windows()):
                    certain = self._arrivals.is_certain(window.id)
                    if certain and window.title and window.id not in self._known:
                        self._choose(window)
                        return str(window.id)
                if asyncio.get_running_loop().time() > until:
                    return ""
                await asyncio.sleep(ASK_EVERY_S)
        finally:
            self._arrivals.end(self._opening)

    def _show(self, title: str) -> dict[str, Any] | None:
        """Lay the window with ``title`` on top; one of the user's is taken in first."""
        for window in reversed(self._desk.windows()):
            if title.lower() in window.title.lower():
                self._choose(window)
                return _named(window)
        for number, name in self._desk.others():
            if title.lower() in name.lower():
                self._desk.take_in(number)
                there = {window.id: window for window in self._desk.windows()}
                self._choose(there[number])
                return _named(there[number])
        return None

    async def _looked_at(self, step: dict[str, Any]) -> dict[str, Any] | None:
        """Do ``step``, and say when nothing is seen of what it typed or pressed."""
        seconds = effect.seconds_for(step)
        if not seconds:
            return await self._step(step)
        window, shape = self._active(), self._shape()
        before = await self._driver.picture(window.process, window.id)
        await self._step(step)
        until = asyncio.get_running_loop().time() + seconds
        while before is not None and self._shape() == shape:
            now = await self._driver.picture(window.process, window.id)
            if now is None or effect.seen(step, before, now):
                return None
            if asyncio.get_running_loop().time() > until:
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
                await self._choose_entry(step["text"])
            case "type":
                window = self._active()
                pace = min(200, round(step.get("ms", 0)))
                text = step["text"].replace("\r\n", "\n")
                values = {"text": text, "literal": True, "delay_ms": pace}
                if await self._in_page(window, lambda page: page.type(text, pace)):
                    return None
                self._meet_nobody(window)
                told = partial(self._keyboard.type, window.id, text, pace)
                otherwise = partial(asyncio.to_thread, told)
                await self._act("type", "type_text", window, otherwise, **values)
            case "open":
                self._fresh.clear()
                try:
                    return await self._opener.open(step, self._folder)
                except OpenError as exc:
                    raise HandError(str(exc)) from None
            case "run":
                self._fresh.clear()
                came = self._arrivals.begin(step["code"])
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
                    self._arrivals.end(came)
            case other:
                raise HandError(f"this place has no step {other!r}")
        return None

    async def _click(self, step: dict[str, Any], button: str, count: int) -> None:
        x, y = self._point(step)
        window = self._at(x, y)
        values: dict[str, Any] = _point_in(window, x, y)
        values |= {"button": button, "count": count}
        held = split_keys(step.get("with", ""))[0]
        if held:
            values["modifier"] = held
        self._choose(window)
        if await self._in_page(
            window, lambda page, at: page.click(at, button, count, held), (x, y)
        ):
            return
        otherwise = None
        spot = self._desk.on_screen(window, x, y)
        if self._desk.loses_clicks(window.id, spot):
            raise HandError(NOT_CLICKED)
        if not held:
            in_qt = self._desk.is_drawn_by_qt(window.id, spot)
            click = self._mouse.click_in_qt if in_qt else self._mouse.click
            told = partial(click, window.id, spot, button, count)
            otherwise = partial(asyncio.to_thread, told)
        if otherwise and self._leaves_out(window, spot):
            await self._tell(window, otherwise)
            return
        if button == "left" and count == 1 and "modifier" not in values:
            self._begin(window)
            # a dialog that is not in front ignores a click, and the driver calls it sent
            if self._desk.press(window, x, y):
                self._fresh.clear()
                return
        await self._act("click", "click", window, otherwise, spot, **values)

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
        values: dict[str, Any] = _point_in(window, x1, y1, "from_")
        values |= {**_point_in(window, x2, y2, "to_"), "button": button}
        values |= {"duration_ms": ms, "steps": min(200, max(2, ms // 16))}
        held = split_keys(step.get("with", ""))[0]
        if held:
            values["modifier"] = held
        self._choose(window)

        async def drag(page: Page, start: Share, end: Share) -> None:
            await page.drag(start, end, button, held, ms, values["steps"])

        if await self._in_page(window, drag, *path):
            return
        otherwise = None
        ends = [self._desk.on_screen(window, *point) for point in path]
        if self._desk.loses_drags(window.id, ends[0]):
            raise HandError(NOT_DRAGGED)
        if not held:
            told = partial(
                self._mouse.drag, window.id, *ends, button, ms, values["steps"]
            )
            otherwise = partial(asyncio.to_thread, told)
            if self._leaves_out(window, ends[0]):
                await self._tell(window, otherwise)
                return
        await self._act("drag", "drag", window, otherwise, **values)

    def _leaves_out(self, window: DeskWindow, spot: tuple[int, int]) -> bool:
        """Whether the driver is not asked to use the mouse in this window: it does not
        see some menus, brings a browser to the front, and waits in vain for Qt."""
        return (
            window.id in self._dropped
            or self._desk.draws_page(window.id)
            or self._desk.is_drawn_by_qt(window.id, spot)
        )

    async def _tell(self, window: DeskWindow, told: Callable[[], Awaitable]) -> None:
        """Do an action of the mouse without the driver."""
        self._begin(window)
        self._fresh.clear()
        with self._desk.acting_on(self._desk.main_of(window)):
            if self._desk.is_turned_to(window.id):
                await asyncio.to_thread(self._keyboard.turn_to, window.id)
            await told()

    async def _scroll(self, step: dict[str, Any]) -> None:
        x, y = self._point(step, self._middle())
        window = self._at(x, y)
        at = _point_in(window, x, y)
        right, down = step.get("dx", 0), step.get("dy", 0)
        if await self._in_page(
            window, lambda page, there: page.scroll(there, right, down), (x, y)
        ):
            return
        for amount, back, on in (
            (down, "up", "down"),
            (right, "left", "right"),
        ):
            if amount:
                direction = back if amount < 0 else on
                values = {**at, "direction": direction, "amount": abs(amount)}
                way = (amount, 0) if back == "left" else (0, amount)
                otherwise = partial(self._scroll_quietly, window, (x, y), way)
                await self._act("scroll", "scroll", window, otherwise, **values)

    async def _key(self, keys: str, count: int) -> None:
        held, key = split_keys(keys)
        if not key:
            raise HandError(f"{keys!r} has no key besides the ones that are held")
        values: dict[str, Any] = {"key": key}
        if held:
            values["modifiers"] = held
        for _ in range(count):
            if self._stop.is_set():
                raise HandError("stopped")
            window = self._active()
            if await self._in_page(window, lambda page: page.press(held, key)):
                continue
            if "win" in held:
                raise HandError(OF_WINDOWS)
            self._meet_nobody(window)
            otherwise = partial(
                asyncio.to_thread, self._press_quietly, window.id, held, key
            )
            await self._act("key", "press_key", window, otherwise, **values)

    def _press_quietly(self, window: int, held: list[str], key: str) -> bool:
        """Press a key without the driver; ``False`` when the window cannot get it."""
        return self._menus.press(window, held, key) or self._keyboard.press(
            window, held, key
        )

    def _meet_nobody(self, window: DeskWindow) -> None:
        """Wait with keys while the user types in another window of the program."""
        front = self._keyboard.shared_with(window.id)
        if front and self._user.works_in(front, TYPES_S):
            raise UserWorksError(self._desk.title_of(front))

    async def _choose_entry(self, path: str) -> None:
        window = self._active()
        self._begin(window)
        self._fresh.clear()
        with self._desk.acting_on(self._desk.main_of(window)):
            try:
                await asyncio.to_thread(self._menus.choose, window.id, path)
            except MenuError as exc:
                raise HandError(str(exc)) from None

    async def _scroll_quietly(
        self, window: DeskWindow, at: tuple[float, float], way: tuple[int, int]
    ) -> bool:
        """Scroll without the driver; ``False`` when nothing is seen to move."""
        before = await self._driver.picture(window.process, window.id)
        if before is None:
            return False
        spot = self._desk.on_screen(window, *at)
        if await asyncio.to_thread(self._pages.scroll, window.id, *spot, *way):
            return True
        for scroll in self._scrolling.ways(window.id, *spot):
            scroll(*way)
            until = asyncio.get_running_loop().time() + SCROLLED_WITHIN_S
            while asyncio.get_running_loop().time() < until:
                await asyncio.sleep(ASK_EVERY_S)
                now = await self._driver.picture(window.process, window.id)
                if now is not None and _moved(before, now):
                    return True
        return False

    async def _in_page(
        self,
        window: DeskWindow,
        act: Callable[..., Awaitable[None]],
        *points: tuple[float, float],
    ) -> bool:
        """Do something in the page of a window; ``False`` when it has none that takes
        orders, or a point lies beside it."""
        found = await self._entrances.page_at(window.id, window.process, window.title)
        if found is None:
            return False
        page, box = found
        shares = [_share(window, box, *point) for point in points]
        if None in shares:
            return False
        self._begin(window)
        before, main = self._shape(), self._desk.main_of(window)
        self._fresh.clear()
        self._desk.documents.before(main)
        with self._desk.acting_on(main):
            try:
                await act(page, *shares)
            except EntranceSlowError:
                if self._shape() == before:
                    raise HandError(UNCLEAR) from None
            except EntranceError as exc:
                raise HandError(f"the program did not do it: {exc}") from None
        self._desk.documents.after(main)
        return True

    async def _listens(self, window: int) -> bool:
        """Whether a window takes keys; one that gives up the front just now may only
        do so a moment later."""
        until = asyncio.get_running_loop().time() + LISTENS_WITHIN_S
        while not await asyncio.to_thread(self._desk.listening.again, window):
            if asyncio.get_running_loop().time() > until:
                return False
            await asyncio.sleep(ASK_EVERY_S)
        return True

    def _begin(self, window: DeskWindow) -> None:
        if self._user.works_in(window.id):
            raise UserWorksError(window.title)
        self._at_work = window

    async def _act(
        self,
        kind: str,
        tool: str,
        window: DeskWindow,
        otherwise: Callable[[], Awaitable[bool]] | None = None,
        spot: tuple[int, int] | None = None,
        **values: Any,
    ) -> None:
        """Let the driver do it, and ``otherwise`` when it refuses; it may take the
        pointer to ``spot`` for a moment.

        Keys and text go the other way first, as the driver calls lost ones sent.
        """
        self._begin(window)
        self._desk.listening.note(window.id)
        with_keys = kind in ("key", "type")
        if with_keys and not await self._listens(window.id):
            raise HandError(NOBODY_LISTENS)
        before = self._shape()
        shown = self._pictures.get(window.id) if window.id in self._fresh else None
        self._fresh.clear()
        main = self._desk.main_of(window)
        self._desk.documents.before(main)
        with self._desk.acting_on(main):
            done, said = with_keys and await otherwise(), None
            if not done:
                async with self._pointer.clicking(spot):
                    said = await self._driver.act(
                        tool, window.process, window.id, **values
                    )
            if said is not None and said.refused and otherwise and not with_keys:
                done = await otherwise()
        self._desk.documents.after(main)
        if done or said.ok:
            return
        if said.refused:
            raise HandError(_why(kind, said))
        if not await self._came_through(window, before, shown):
            raise HandError(UNCLEAR)

    async def _came_through(
        self, window: DeskWindow, before: list, shown: Image.Image | None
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

    async def _words(self, region: list[int] | None) -> list[dict[str, Any]]:
        if self._read is None:
            raise HandError(NO_WORDS)
        image = await self._image(region)
        left, top = region[:2] if region else (0, 0)
        read = await asyncio.to_thread(self._read, image, left, top)
        known = await self._words_of_pages(region or (0, 0, *self._desk.size))
        return known + beside(read, known) if known else read

    async def _words_of_pages(self, region: Sequence[int]) -> list[dict[str, Any]]:
        """The words that programs with a page have there themselves, as far as no
        other window lies on them."""
        there, lines = self._desk.windows(), []
        for number, window in enumerate(there):
            found = await self._entrances.page_at(
                window.id, window.process, window.title
            )
            if found is None:
                continue
            page, box = found
            try:
                shares = await page.pieces()
            except EntranceError:
                continue
            pieces = [_on_desk(window, box, piece) for piece in shares]
            above = there[number + 1 :]
            lines += lines_of([p for p in pieces if _is_seen(p, region, above)])
        return lines

    async def _png(self, region: list[int] | None) -> bytes:
        return await asyncio.to_thread(_packed, await self._image(region))

    async def _image(self, region: list[int] | None) -> Image.Image:
        image = Image.new("RGB", self._desk.size, BACKGROUND)
        there = self._desk.windows()
        for window in there:
            picture = await self._picture_of(window)
            if picture is not None:
                self._pictures[window.id] = picture
                self._fresh.add(window.id)
            # a program busy with its dialog gives none; the last one is still right
            picture = picture or self._pictures.get(window.id)
            if picture is not None:
                if window.scale != 1:
                    picture = picture.resize((window.width, window.height))
                image.paste(picture, (window.x, window.y))
        ids = {window.id for window in there}
        self._pictures = {k: v for k, v in self._pictures.items() if k in ids}
        self._dropped &= ids
        if region:
            x, y, width, height = region
            image = image.crop((x, y, x + width, y + height))
        return image

    async def _picture_of(self, window: DeskWindow) -> Image.Image | None:
        if window.id not in self._dropped:
            picture = await self._driver.picture(window.process, window.id)
            if picture is not None or window.title:
                return picture
        drawn = await asyncio.to_thread(self._popups.picture, window.id)
        if drawn is not None:
            self._dropped.add(window.id)
        return drawn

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
                "users": window.users,
            }
            for window in self._desk.windows()
            if window.title
        ]

    def _choose(self, window: DeskWindow) -> None:
        self._chosen = window.id
        self._there_then = {there.id for there in self._desk.windows()}
        self._desk.raise_up(window.id)

    def _active(self) -> DeskWindow:
        """The window that gets the keys."""
        window = self._active_of(self._desk.windows())
        if window is None:
            raise HandError(NOTHING_OPEN)
        return window

    def _active_of(self, windows: list[DeskWindow]) -> DeskWindow | None:
        """The newest since the last click, else the clicked one, else the top one."""
        listening = [window for window in windows if window.title and window.enabled]
        new = [window for window in listening if window.id not in self._there_then]
        clicked = [window for window in listening if window.id == self._chosen]
        window = next(reversed(new or clicked or listening), None)
        if window is None:
            return None
        gets_them = self._desk.takes_keys_for(window.id)
        return next((one for one in listening if one.id == gets_them), window)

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


NOTHING_OPEN = (
    "no program is open here; an `open` step opens one, and computer_look with `window` "
    "shows one that the user has open"
)


def _named(window: DeskWindow) -> dict[str, Any]:
    return {"title": window.title, "users": window.users}


def _point_in(
    window: DeskWindow, x: float, y: float, prefix: str = ""
) -> dict[str, float]:
    inner_x, inner_y = window.inside(x, y)
    return {f"{prefix}x": inner_x, f"{prefix}y": inner_y}


def _share(window: DeskWindow, box: Box, x: float, y: float) -> Share | None:
    """A point of the desk as a share of the page that lies in a window at ``box``."""
    inner_x, inner_y = window.inside(x, y)
    share = (inner_x - box[0]) / box[2], (inner_y - box[1]) / box[3]
    return share if all(0 <= part < 1 for part in share) else None


def _on_desk(window: DeskWindow, box: Box, piece: Piece) -> Piece:
    """A word of a page with its box in pixels of the desk."""
    text, x, y, width, height = piece
    left, top, full_w, full_h = box
    scale = window.scale
    return (
        text,
        window.x + (left + x * full_w) * scale,
        window.y + (top + y * full_h) * scale,
        width * full_w * scale,
        height * full_h * scale,
    )


def _is_seen(piece: Piece, region: Sequence[int], above: list[DeskWindow]) -> bool:
    _, left, top, width, height = piece
    x, y = left + width / 2, top + height / 2
    inside = 0 <= x - region[0] < region[2] and 0 <= y - region[1] < region[3]
    return inside and not any(window.holds(x, y) for window in above)


def _why(kind: str, said: Answer) -> str:
    return REFUSED.get(kind) or f"{REFUSED_ELSE} (the driver says: {said.text})"


def _moved(before: Image.Image, now: Image.Image, least: int = SCROLLED_PIXELS) -> bool:
    if before.size != now.size:
        return True
    left, top, right, bottom = ImageChops.difference(before, now).getbbox() or [0] * 4
    return min(right - left, bottom - top) >= least


def _packed(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, "PNG", compress_level=PNG_LEVEL)
    return out.getvalue()
