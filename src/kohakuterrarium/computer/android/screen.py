"""The screen of a phone: pictures, the open activity, words, and steps."""

import asyncio
import io
import re
import shlex
import struct
import xml.etree.ElementTree as ElementTree
from typing import Any

from PIL import Image

from kohakuterrarium.computer.android.hand.control import Control
from kohakuterrarium.computer.android.hand.fingers import LONG_MS, TAP_MS, Fingers
from kohakuterrarium.computer.android.hand.keys import split
from kohakuterrarium.computer.android.phone.adb import Phone
from kohakuterrarium.computer.errors import ScreenError
from kohakuterrarium.computer.places.protocol import Region, Window, Words

DRAG_MS, MOVE_MS = 500, 300
SCRIPT_S = 60
OUTPUT_BYTES = 20_000
HOME = "/sdcard"
VIEW_QUALITY = 80
RGBA = 1
FOCUS = "dumpsys window displays | grep -E 'mCurrentFocus|mFocusedApp'"
APP = re.compile(r"mFocusedApp=ActivityRecord\{\S+ \S+ (\S+)")
FRONT = re.compile(r"mCurrentFocus=Window\{\S+ \S+ ([^}]+)\}")
BOUNDS = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")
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
    """The ``Screen`` of one phone; every connection has a finger of its own."""

    def __init__(self, phone: Phone, control: Control, note: str = "") -> None:
        self._phone = phone
        self._control = control
        self._fingers = Fingers(control)
        self._size = (0, 0)
        self._seen: bytes | None = None
        self.note = note

    @classmethod
    async def connect(cls, phone: Phone, note: str = "") -> "PhoneScreen":
        screen = cls(phone, await Control.start(phone), note)
        await screen._pixels()
        return screen

    @property
    def size(self) -> tuple[int, int]:
        """The size at the last picture; it changes when the phone is turned."""
        return self._size

    @property
    def alive(self) -> bool:
        return self._control.alive

    async def picture(
        self, region: Region | None = None, *, pointer: bool = True
    ) -> bytes:
        raw = await self._pixels()
        return await asyncio.to_thread(_png, raw, self._size, region)

    async def view(self, *, fresh: bool = False) -> bytes | None:
        raw = await self._pixels()
        if raw == self._seen and not fresh:
            return None
        self._seen = raw
        return await asyncio.to_thread(_jpeg, raw, self._size)

    async def windows(self) -> list[Window]:
        """The activity in front, and what the system shows over it."""
        said = (await self._phone.output(FOCUS)).decode("utf-8", "replace")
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
            said = await self._phone.output(WORDS, timeout=WORDS_S)
            start, end = said.find(b"<?xml"), said.rfind(b"</hierarchy>")
            if start >= 0 and end >= 0:
                return _words(said[start : end + len(b"</hierarchy>")], region)
        raise ScreenError("the words cannot be read while the screen keeps moving")

    async def exists(self, path: str) -> bool:
        return (await self._phone.shell(f"[ -e {shlex.quote(path)} ]")).code == 0

    async def perform(self, step: dict[str, Any]) -> dict[str, Any] | None:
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
                if await fingers.write(step["text"], step.get("ms", 0)):
                    await self._phone.shell(CLOSE_CLIPBOARD)
            case other:
                raise ScreenError(f"this screen has no step {other!r}")
        return None

    async def let_go(self) -> None:
        await self._fingers.let_go()

    async def close(self) -> None:
        await self._control.close()

    def _point(self, step: dict[str, Any]) -> tuple[float, float]:
        return (step["x"], step["y"]) if "x" in step else self._fingers.at

    async def _run(self, step: dict[str, Any]) -> dict[str, Any]:
        if step.get("language", "bash") != "bash":
            raise ScreenError("the phone has no Python; write the script for its shell")
        seconds = step.get("timeout", SCRIPT_S)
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
        raw = await self._phone.output("screencap")
        if len(raw) < 16:
            raise ScreenError("the phone gave no picture")
        width, height, kind = struct.unpack("<3I", raw[:12])
        if kind != RGBA or len(raw) != 16 + width * height * 4:
            raise ScreenError("the phone gave a picture of an unknown kind")
        self._size = (width, height)
        return raw


def _image(raw: bytes, size: tuple[int, int]) -> Image.Image:
    return Image.frombuffer("RGBX", size, memoryview(raw)[16:]).convert("RGB")


def _png(raw: bytes, size: tuple[int, int], region: Region | None) -> bytes:
    image = _image(raw, size)
    if region is not None:
        x, y, width, height = region
        image = image.crop((x, y, x + width, y + height))
    out = io.BytesIO()
    image.save(out, "PNG", compress_level=3)
    return out.getvalue()


def _jpeg(raw: bytes, size: tuple[int, int]) -> bytes:
    out = io.BytesIO()
    _image(raw, size).save(out, "JPEG", quality=VIEW_QUALITY)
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
