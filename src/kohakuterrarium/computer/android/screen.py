"""The screen of a phone: pictures, the open activity, words, and steps."""

import asyncio
import io
import re
import shlex
import struct
import xml.etree.ElementTree as ElementTree
from contextlib import suppress
from typing import Any

from PIL import Image

from kohakuterrarium.computer.android.hand.control import Control
from kohakuterrarium.computer.android.hand.fingers import LONG_MS, TAP_MS, Fingers
from kohakuterrarium.computer.android.hand.keys import split
from kohakuterrarium.computer.android.hand.sound import PhoneHearing, PhoneRecording
from kohakuterrarium.computer.android.live.call import CallError
from kohakuterrarium.computer.android.live.effect import PhoneEffect
from kohakuterrarium.computer.android.live.view import PhoneView
from kohakuterrarium.computer.android.phone.running import RunningPhone
from kohakuterrarium.computer.errors import (
    ScreenError,
    ScreenLostError,
    StepUnsureError,
)
from kohakuterrarium.computer.places.protocol import Region, Window, Words
from kohakuterrarium.screen import effect
from kohakuterrarium.computer.shared.picture import for_a_person
from kohakuterrarium.computer.shared.quality import VIEW_QUALITY
from kohakuterrarium.computer.shared.watch import changed
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

DRAG_MS, MOVE_MS = 500, 300
# An app on a phone begins to draw this much later than a program on a desktop.
PHONE_S = 0.35
OUTPUT_BYTES = 20_000
HOME = "/sdcard"
RGBA, HEAD_BYTES = 1, 16
READ_S, READ_TIMES = 30.0, 3
BACK_S = 15.0
# Pictures one by one for this long, before the emulator is asked for a stream again.
WITHOUT_STREAM_S = 10.0
ENDED = "the phone has ended"
INTERRUPTED = (
    "the connection to the phone broke off during this step; the phone goes on, so "
    "look at what came of it"
)
FOCUS = "dumpsys window displays | grep -E 'mCurrentFocus|mFocusedApp'"
APP = re.compile(r"mFocusedApp=ActivityRecord\{\S+ \S+ (\S+)")
FRONT = re.compile(r"mCurrentFocus=Window\{\S+ \S+ ([^}]+)\}")
BOUNDS = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")
# What the keyboard writes to; no field is null there.
LISTENS = "dumpsys input_method | grep -E '^ *mServedInputConnection='"
NO_LISTENER = "=null"
NO_FIELD = (
    "typed, but no text field was chosen, so the text may be nowhere: tap the field "
    "before you type"
)
AS_KEYS = "no text field was chosen, so it went to the app as keys"
# The dump needs a moment without movement, which a running film never has.
WORDS = "uiautomator dump /dev/tty"
WORDS_S = 20.0
# Android shows a card with the text after a paste, over the lower part of the app.
CLOSE_CLIPBOARD = (
    "for i in 1 2 3 4 5 6; do "
    "if dumpsys window windows | grep -q ClipboardOverlay; then "
    "am broadcast -a android.intent.action.CLOSE_SYSTEM_DIALOGS; break; fi; "
    "sleep 0.05; done"
)


class PhoneScreen:
    """The ``Screen`` of one phone; every connection has a finger of its own.

    The emulator drops the connections to a running phone now and then. They are
    made anew, and the screen is lost only when the phone itself has ended.
    """

    def __init__(self, running: RunningPhone, control: Control, note: str = "") -> None:
        self._running = running
        self._phone = running.phone
        self._control = control
        self._fingers = Fingers(control)
        self._size = (0, 0)
        self._seen: bytes | None = None
        self._stream = PhoneView(running)
        self._stream_from = 0.0
        self._effect = PhoneEffect(PhoneView(running), self._whole)
        self.slow = False
        self._ended = False
        # whether a connection ended while the finger or a key was down
        self._cut = False
        self._mended = asyncio.Event()
        self._mended.set()
        self._keeping = asyncio.create_task(self._keep())
        self.note = note

    @classmethod
    async def connect(cls, running: RunningPhone, note: str = "") -> "PhoneScreen":
        screen = cls(running, await Control.start(running.phone), note)
        try:
            await screen._pixels()
        except BaseException:
            await screen.close()
            raise
        return screen

    @property
    def size(self) -> tuple[int, int]:
        """The size at the last picture; it changes when the phone is turned."""
        return self._size

    @property
    def alive(self) -> bool:
        return not self._ended

    @property
    def away(self) -> bool:
        return not self._ended and not self._control.alive

    async def picture(
        self, region: Region | None = None, *, pointer: bool = True
    ) -> bytes:
        raw = await self._pixels()
        return await asyncio.to_thread(_png, raw, self._size, region)

    async def view(
        self,
        *,
        fresh: bool = False,
        fit: tuple[int, int] | None = None,
        quality: int = VIEW_QUALITY,
        wait: float = 0.0,
    ) -> bytes | None:
        now = asyncio.get_running_loop().time
        if now() >= self._stream_from:
            try:
                jpeg = await self._stream.next(
                    fresh=fresh, fit=fit, quality=quality, wait=wait
                )
                self._size = _turned(self._size, self._stream.turned)
                self.slow = False
                return jpeg
            except CallError as exc:
                logger.debug("The phone gives pictures one by one", reason=str(exc))
                self._stream_from = now() + WITHOUT_STREAM_S
                self.slow = True

        async def look() -> bytes | None:
            raw = await self._pixels()
            if raw == self._seen and not fresh:
                return None
            self._seen = raw
            return raw

        raw = await changed(look, wait)
        if raw is None:
            return None
        size = self._size
        return await asyncio.to_thread(
            lambda: for_a_person(_image(raw, size), fit, quality)
        )

    async def windows(self) -> list[Window]:
        """The activity in front, and what the system shows over it."""
        said = (await self._read(FOCUS)).decode("utf-8", "replace")
        titles = [_full_name(name) for name in APP.findall(said)[-1:]]
        for name in FRONT.findall(said)[-1:]:
            # a menu belongs to the activity that opened it
            if not name.startswith("PopupWindow:") and name not in titles:
                titles.append(name)
        return [
            Window(title, title, 0, 0, *self._size, title == titles[-1])
            for title in titles
        ]

    async def words(self, region: Region | None = None) -> list[Words]:
        """The texts the apps tell the system, which are exact but not drawn ones."""
        for _ in range(2):
            said = await self._read(WORDS, WORDS_S)
            start, end = said.find(b"<?xml"), said.rfind(b"</hierarchy>")
            if start >= 0 and end >= 0:
                return _words(said[start : end + len(b"</hierarchy>")], region)
        raise ScreenError("the words cannot be read while the screen keeps moving")

    async def exists(self, path: str, text: str = "") -> bool:
        path = shlex.quote(path)
        there = f"grep -qF -e {shlex.quote(text)} {path}" if text else f"[ -e {path} ]"
        said = await self._read(f"{there} && echo there")
        return bool(said.strip())

    async def perform(self, step: dict[str, Any]) -> dict[str, Any] | None:
        before = await self._before(step)
        while True:
            control = await self._standing()
            if self._cut:
                self._cut = False
                raise StepUnsureError(INTERRUPTED)
            given = control.given
            try:
                note = await self._perform(step)
                if control.given > given and not control.alive:
                    raise StepUnsureError(INTERRUPTED)
                return await self._with_effect(step, before, note)
            except ScreenLostError as exc:
                await self._back()
                if step["do"] == "run" or control.given > given:
                    raise StepUnsureError(INTERRUPTED) from exc

    async def _before(self, step: dict[str, Any]) -> Image.Image | None:
        """The phone before a step that types or presses, else ``None``."""
        if effect.seconds_for(step):
            with suppress(ScreenError):
                return await self._effect.look(self._size)
        return None

    async def _with_effect(
        self,
        step: dict[str, Any],
        before: Image.Image | None,
        note: dict[str, Any] | None,
    ) -> dict[str, Any] | None:
        """``note``, or that nothing is seen of what ``step`` typed or pressed."""
        if before is None or note == {"text": NO_FIELD}:
            return note
        with suppress(ScreenError):
            seconds = effect.seconds_for(step) + PHONE_S
            if not await self._effect.shows(step, before, seconds):
                return {"text": NO_FIELD} if note else effect.unseen(step)
        return note

    async def _whole(self) -> Image.Image:
        return _image(await self._pixels(), self._size)

    async def _takes_text(self) -> bool:
        """Whether a text field listens, which one that was just tapped does soon."""
        until = asyncio.get_running_loop().time() + effect.TYPED_S
        while True:
            said = (await self._read(LISTENS)).decode("utf-8", "replace")
            if NO_LISTENER not in said:
                return True
            if asyncio.get_running_loop().time() > until:
                return False
            await asyncio.sleep(effect.LOOK_EVERY_S)

    async def _perform(self, step: dict[str, Any]) -> dict[str, Any] | None:
        fingers = self._fingers
        fingers.size = self._size
        held = split(step.get("with", ""))
        match step["do"]:
            case "run":
                return await self._run(step)
            case "move" if "path" in step:
                path = [fingers.at, *step["path"]]
                await fingers.glide(path, step.get("ms", MOVE_MS))
            case "move":
                await fingers.move((step["x"], step["y"]))
            case "click":
                long = step.get("button", "left") == "right"
                ms = max(LONG_MS if long else TAP_MS, step.get("ms", 0))
                await fingers.keys_down(held)
                await fingers.tap(self._point(step), step.get("count", 1), ms)
                await fingers.keys_up(held)
            case "down":
                await fingers.down(self._point(step))
            case "up":
                await fingers.move(self._point(step))
                await fingers.up()
            case "drag":
                await fingers.keys_down(held)
                await fingers.drag(step["path"], step.get("ms", DRAG_MS))
                await fingers.keys_up(held)
            case "scroll":
                fingers.at = self._point(step)
                await fingers.keys_down(held)
                await fingers.scroll(step.get("dx", 0), step.get("dy", 0))
                await fingers.keys_up(held)
            case "key":
                combo = split(step["keys"])
                for _ in range(step.get("count", 1)):
                    await fingers.keys_down(combo)
                    await asyncio.sleep(max(TAP_MS, step.get("ms", 0)) / 1000)
                    await fingers.keys_up(combo)
            case "keys_down":
                await fingers.keys_down(split(step["keys"]))
            case "keys_up":
                await fingers.keys_up(split(step["keys"]))
            case "type":
                listens = await self._takes_text()
                pasted = await fingers.write(step["text"], step.get("ms", 0))
                if pasted:
                    await self._phone.shell(CLOSE_CLIPBOARD)
                if listens:
                    return None
                return {"text": NO_FIELD if pasted else AS_KEYS}
            case other:
                raise ScreenError(f"this screen has no step {other!r}")
        return None

    async def listen(self, seconds: float) -> PhoneRecording:
        await self._standing()
        return await PhoneRecording.begin(self._phone, seconds)

    async def hear(self) -> PhoneHearing:
        await self._standing()
        return await PhoneHearing.begin(self._phone)

    async def let_go(self) -> None:
        # what a lost connection held is let go by the phone itself
        self._cut = False
        with suppress(ScreenLostError):
            await self._fingers.let_go()

    async def close(self) -> None:
        self._ended = True
        self._keeping.cancel()
        await asyncio.wait({self._keeping})
        await self._stream.close()
        await self._effect.close()
        await self._control.close()

    async def _keep(self) -> None:
        """Take the control up again whenever its connection ends."""
        while True:
            await self._control.ended()
            self._mended.clear()
            try:
                await self._control.close()
                await self._back()
                self._control = await Control.start(self._phone)
                self._cut = self._cut or self._fingers.holding
                self._fingers = Fingers(self._control)
            except ScreenError:
                self._ended = True
                return
            finally:
                self._mended.set()

    async def _standing(self) -> Control:
        """The control, once its connection stands."""
        while self.away:
            await self._mended.wait()
            # the end of a connection is noticed a moment before it is mended
            await asyncio.sleep(0)
        if self._ended:
            raise ScreenLostError(ENDED)
        return self._control

    async def _back(self) -> None:
        """Wait for a phone that is away; raises when it has ended."""
        until = asyncio.get_running_loop().time() + BACK_S
        while asyncio.get_running_loop().time() < until:
            if not await self._running.alive():
                break
            with suppress(ScreenError):
                await self._phone.shell("true", 5)
                return
        self._ended = True
        raise ScreenLostError(ENDED)

    async def _read(
        self, command: str, timeout: float = READ_S, size: int = 0
    ) -> bytes:
        """What ``command`` writes, at least ``size`` bytes; it may run twice."""
        for _ in range(READ_TIMES):
            with suppress(ScreenLostError):
                if len(said := await self._phone.output(command, timeout)) >= size:
                    return said
            await self._back()
        raise ScreenError("the connection to the phone breaks off again and again")

    def _point(self, step: dict[str, Any]) -> tuple[float, float]:
        return (step["x"], step["y"]) if "x" in step else self._fingers.at

    async def _run(self, step: dict[str, Any]) -> dict[str, Any]:
        if step.get("language", "bash") != "bash":
            raise ScreenError("the phone has no Python; write the script for its shell")
        seconds = step["timeout"]
        code = shlex.quote(step["code"])
        # the phone ends the script itself, a little after nobody waits any more
        command = f"cd {HOME}; timeout -s KILL {seconds + 1:g} sh -c {code}"
        said = await self._phone.shell(command, seconds, partly=True)
        return {
            "exit": said.code,
            "text": said.out[-OUTPUT_BYTES:].decode("utf-8", "replace").strip(),
            "cut": len(said.out) > OUTPUT_BYTES,
        }

    async def _pixels(self) -> bytes:
        for _ in range(READ_TIMES):
            raw = await self._read("screencap", size=HEAD_BYTES)
            width, height, kind = struct.unpack("<3I", raw[:12])
            if kind != RGBA:
                raise ScreenError("the phone gave a picture of an unknown kind")
            if len(raw) == HEAD_BYTES + width * height * 4:
                self._size = (width, height)
                return raw
        raise ScreenError("the pictures of the phone break off again and again")


def _turned(size: tuple[int, int], degrees: int) -> tuple[int, int]:
    """The size of a phone that is turned; upright it is higher than wide."""
    short, long = sorted(size)
    return (long, short) if degrees % 180 else (short, long)


def _image(raw: bytes, size: tuple[int, int]) -> Image.Image:
    return Image.frombuffer("RGBX", size, memoryview(raw)[HEAD_BYTES:]).convert("RGB")


def _png(raw: bytes, size: tuple[int, int], region: Region | None) -> bytes:
    image = _image(raw, size)
    if region is not None:
        x, y, width, height = region
        image = image.crop((x, y, x + width, y + height))
    out = io.BytesIO()
    image.save(out, "PNG", compress_level=3)
    return out.getvalue()


def _words(xml: bytes, region: Region | None) -> list[Words]:
    found = []
    for node in ElementTree.fromstring(xml).iter("node"):
        text = node.get("text") or node.get("content-desc") or ""
        box = BOUNDS.fullmatch(node.get("bounds", ""))
        if not text.strip() or box is None:
            continue
        left, top, right, bottom = map(int, box.groups())
        if region is None or _touch(region, (left, top, right, bottom)):
            line = " ".join(text.split())
            found.append(Words(line, left, top, right - left, bottom - top))
    return found


def _touch(region: Region, box: tuple[int, int, int, int]) -> bool:
    x, y, width, height = region
    left, top, right, bottom = box
    return left < x + width and right > x and top < y + height and bottom > y


def _full_name(activity: str) -> str:
    """``app/.Main`` as the system writes it elsewhere: ``app/app.Main``."""
    app, _, name = activity.partition("/")
    return f"{app}/{app}{name}" if name.startswith(".") else activity
