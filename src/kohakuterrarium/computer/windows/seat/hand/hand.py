"""Look at the seat, and do steps in it with its own mouse and keyboard."""

import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.computer.shared.files import is_there
from PIL import Image, ImageChops

from kohakuterrarium.computer.shared.quality import VIEW_QUALITY

CLICK_MS = 30.0
SETTLE_S = 0.05
MOVE_STEP_S = 0.008

# How long a window has to show what was typed.
SEEN_S, LOOK_EVERY_S = 1.5, 0.04
# A window that stays the same as long as this has drawn what it got.
DRAWN_S = 0.12
# A letter changes more than a caret that blinks.
WRITTEN_PIXELS = 4
SHOWN_CHARS = 20
NOT_SEEN = (
    "typed, but nothing in the window in front is seen to have changed: look where the "
    "text went, and click where it is to go before you type it again"
)
NOT_TAKEN = (
    "nothing in the window in front is seen to have changed from {text!r}, which went "
    "as text and not with keys. Look whether it is there. Some programs take nothing but "
    "keys: then put the text on the "
    "clipboard with a `run` step (Set-Clipboard) and paste it with ctrl+v. If it was "
    "not in a text field, click there first"
)
IN_THE_WAY = (
    "{part}: this program takes only keys, and the input method of this desktop would "
    "make other characters of them. Put the text on the clipboard with a `run` step "
    "(Set-Clipboard) and paste it with ctrl+v. Typing works here once the user adds an "
    "English keyboard in the language settings of Windows"
)
SHIFT_IS_LATE = (
    "typed with keys that the input method of this desktop looks at, and some programs, such "
    "as Blender, then get capitals and signs with Shift wrong: look at what arrived. If "
    "it is wrong, put the text on the clipboard with a `run` step (Set-Clipboard) and "
    "paste it with ctrl+v. It does not happen once the user adds an English keyboard in "
    "the language settings of Windows"
)

Script = Callable[[str, str, float, Path, threading.Event], dict[str, Any]]


class HandError(Exception):
    """Something the seat cannot do; the text says what."""


@dataclass
class Piece:
    """Text that is typed in one way, and what the window showed before it."""

    by_key: bool
    before: Image.Image
    text: str = ""
    was_seen: bool = False


class SeatHand:
    """One seat; ``answer`` does what one request asks for.

    The seat is the creature's own: all that is on its screen can be seen and used.
    """

    def __init__(
        self, api, devices, eyes, cards, script: Script, stop: threading.Event
    ) -> None:
        self._api = api
        self._devices = devices
        self._eyes = eyes
        self._cards = cards
        self._script = script
        self._stop = stop
        self.hurried = threading.Event()
        self._folder = Path.home()
        self._held_keys: list[int] = []
        self._held_buttons: list[str] = []

    def answer(self, request: dict[str, Any]) -> dict[str, Any]:
        match request["op"]:
            case "ready":
                return {}
            case "folder":
                self._folder = Path(request["path"])
                return {}
            case "size":
                return dict(zip(("width", "height"), self._devices.size))
            case "picture":
                pointer = request.get("pointer", True)
                return {"data": self._eyes.png(request.get("region"), pointer)}
            case "view":
                asked = ("fresh", "fit", "quality", "wait")
                values = {name: request[name] for name in asked if name in request}
                return {"data": self._view(**values), "waited": True}
            case "words":
                return {"words": self._eyes.words(request.get("region"))}
            case "windows":
                return {"windows": self._listed()}
            case "cards":
                return {"cards": self._cards.misplaced()}
            case "exists":
                path = self._folder / request["path"]
                return {"exists": is_there(path, request.get("text", ""))}
            case "let_go":
                self.let_go()
                return {}
            case "step":
                return {"note": self._step(request["step"])}
        raise HandError(f"unknown request {request['op']!r}")

    def _view(self, fresh=False, fit=None, quality=VIEW_QUALITY, wait=0.0):
        return self._eyes.view(self.hurried, fresh, fit, quality, wait)

    def let_go(self) -> None:
        """Release every key and button that is still held."""
        while self._held_buttons:
            self._devices.button(self._held_buttons.pop(), False)
        while self._held_keys:
            self._devices.key(self._held_keys.pop(), False)

    def _step(self, step: dict[str, Any]) -> dict[str, Any] | None:
        button = step.get("button", "left")
        match step["do"]:
            case "move" if "path" in step:
                self._glide([self._devices.position(), *step["path"]], step, 300)
            case "move":
                self._to(step["x"], step["y"])
            case "click":
                self._go_to(step)
                with_keys = self._press(step.get("with", ""))
                for _ in range(step.get("count", 1)):
                    self._button(button, True)
                    time.sleep(max(CLICK_MS, step.get("ms", 0)) / 1000)
                    self._button(button, False)
                    time.sleep(SETTLE_S)
                self._release(with_keys)
            case "down":
                self._go_to(step)
                self._button(button, True)
            case "up":
                if "x" in step:
                    self._devices.move(step["x"], step["y"])
                self._button(button, False)
            case "drag":
                self._to(*step["path"][0])
                with_keys = self._press(step.get("with", ""))
                self._button(button, True)
                time.sleep(SETTLE_S)
                self._glide(step["path"], step, 500)
                time.sleep(SETTLE_S)
                self._button(button, False)
                self._release(with_keys)
            case "scroll":
                self._go_to(step)
                with_keys = self._press(step.get("with", ""))
                self._turn_wheel(step.get("dx", 0), step.get("dy", 0))
                self._release(with_keys)
            case "key":
                with self._devices.letters as letters:
                    if gives_letter(step["keys"]):
                        letters.make_plain()
                    for _ in range(step.get("count", 1)):
                        self._go_on()
                        pressed = self._press(step["keys"])
                        time.sleep(max(CLICK_MS, step.get("ms", 0)) / 1000)
                        self._release(pressed)
            case "keys_down":
                with self._devices.letters as letters:
                    if gives_letter(step["keys"]):
                        letters.make_plain()
                    self._press(step["keys"])
            case "keys_up":
                self._release([self._code(name) for name in split(step["keys"])])
            case "type":
                return self._type(step["text"], step.get("ms", 8))
            case "run":
                return self._script(
                    step.get("language", "bash"),
                    step["code"],
                    step["timeout"],
                    self._folder,
                    self._stop,
                )
            case other:
                raise HandError(f"this seat has no step {other!r}")
        return None

    def _go_to(self, step: dict[str, Any]) -> None:
        self._to(*((step["x"], step["y"]) if "x" in step else self._devices.position()))
        time.sleep(SETTLE_S)

    def _to(self, x: float, y: float) -> None:
        self._devices.move(x, y)

    def _glide(self, path, step: dict[str, Any], usual_ms: float) -> None:
        """Move through every point of ``path`` at one speed."""
        ms = step.get("ms", usual_ms)
        legs = list(zip(path, path[1:]))
        lengths = [max(1e-6, math.dist(a, b)) for a, b in legs]
        for (a, b), length in zip(legs, lengths):
            count = max(2, int(ms * length / sum(lengths) / (MOVE_STEP_S * 1000)))
            for i in range(1, count + 1):
                self._go_on()
                part = i / count
                self._devices.move(*(p + (q - p) * part for p, q in zip(a, b)))
                time.sleep(MOVE_STEP_S)

    def _turn_wheel(self, dx: int, dy: int) -> None:
        for amount, sideways in ((-dy, False), (dx, True)):
            for _ in range(abs(amount)):
                self._go_on()
                self._devices.wheel(1 if amount > 0 else -1, sideways)
                time.sleep(0.02)

    def _button(self, name: str, down: bool) -> None:
        self._devices.button(name, down)
        if down:
            self._held_buttons.append(name)
        elif name in self._held_buttons:
            self._held_buttons.remove(name)

    def _press(self, keys: str) -> list[int]:
        codes = [self._code(name) for name in split(keys)]
        for code in codes:
            self._devices.key(code, True)
            self._held_keys.append(code)
        return codes

    def _release(self, codes: list[int]) -> None:
        for code in reversed(codes):
            self._devices.key(code, False)
            if code in self._held_keys:
                self._held_keys.remove(code)

    def _type(self, text: str, gap_ms: float) -> dict[str, Any] | None:
        """Type with keys as far as there are keys, and say what had no effect."""
        # the first piece of each kind is looked at: with a key, and without one
        seen: dict[bool, Piece] = {}
        with self._devices.letters as letters:
            piece: Piece | None = None
            with_shift, left = False, ""
            text = text.replace("\r\n", "\n")
            for index, char in enumerate(text):
                self._go_on()
                if char in "\n\t":
                    self._end(piece)
                    piece = None
                    self._release(self._press("enter" if char == "\n" else "tab"))
                    letters.moved_on()
                    time.sleep(gap_ms / 1000)
                    continue
                stroke = None if self._held_keys else letters.stroke(char)
                if letters.in_the_way:
                    left = text[index:]
                    break
                by_key = stroke is not None
                if piece is not None and piece.by_key != by_key:
                    self._end(piece)
                    piece = None
                if piece is None and by_key not in seen and not char.isspace():
                    before = self._still_picture() if seen else self._front_picture()
                    piece = seen[by_key] = Piece(by_key, before)
                if piece is not None:
                    piece.text += char
                if stroke is not None:
                    self._devices.stroke(stroke)
                    with_shift = with_shift or bool(stroke.held)
                else:
                    self._devices.character(char)
                time.sleep(gap_ms / 1000)
            self._end(piece)
        unseen = [piece for piece in seen.values() if not piece.was_seen]
        notes = [self._without_effect(unseen)] if unseen else []
        if left:
            part = f"not typed from {shortened(left)!r} on"
            notes.append(IN_THE_WAY.format(part=part if left != text else "not typed"))
        elif letters.is_slow and with_shift:
            notes.append(SHIFT_IS_LATE)
        return {"text": ". Also: ".join(notes)} if notes else None

    def _end(self, piece: "Piece | None") -> None:
        """Wait until the window shows ``piece``, for a moment at most."""
        until = time.monotonic() + SEEN_S
        while piece is not None and not piece.was_seen:
            piece.was_seen = written(piece.before, self._front_picture())
            if time.monotonic() > until:
                return
            time.sleep(0 if piece.was_seen else LOOK_EVERY_S)

    def _still_picture(self) -> Image.Image:
        """The window in front once it has drawn what was typed, or after a moment."""
        until = time.monotonic() + SEEN_S
        now = self._front_picture()
        while time.monotonic() < until:
            time.sleep(DRAWN_S)
            before, now = now, self._front_picture()
            if not written(before, now):
                break
        return now

    def _front_picture(self) -> Image.Image:
        """What the window in front shows, the whole seat when there is none."""
        width, height = self._devices.size
        front = self._api.front()
        left, top, wide, high = self._api.frame(front) if front else (0, 0, 0, 0)
        right, bottom = min(width, left + wide), min(height, top + high)
        left, top = max(0, left), max(0, top)
        if right <= left or bottom <= top:
            return self._eyes.image()
        return self._eyes.image((left, top, right - left, bottom - top))

    def _without_effect(self, pieces: "list[Piece]") -> str:
        if all(piece.by_key for piece in pieces):
            return NOT_SEEN
        kept = next(piece.text for piece in pieces if not piece.by_key)
        return NOT_TAKEN.format(text=shortened(kept))

    def _code(self, name: str) -> int:
        code = self._devices.code_of(name)
        if not code:
            raise HandError(f"there is no key {name!r}")
        return code

    def _go_on(self) -> None:
        if self._stop.is_set():
            raise HandError("stopped")

    def _listed(self) -> list[dict[str, Any]]:
        """Every window of the seat that shows, the lowest first."""
        front, found = self._api.front(), []
        for window in reversed(list(self._api.windows())):
            title = self._api.title(window)
            hidden = self._api.is_minimised(window) or self._api.is_furniture(window)
            if title and not hidden:
                box = zip(("x", "y", "width", "height"), self._api.frame(window))
                row = {"id": str(window), "title": title, **dict(box)}
                found.append({**row, "active": window == front})
        return found


def written(before: Image.Image, now: Image.Image) -> bool:
    """Whether more changed than a caret that blinks."""
    if before.size != now.size:
        return True
    box = ImageChops.difference(before, now).getbbox()
    return box is not None and min(box[2] - box[0], box[3] - box[1]) >= WRITTEN_PIXELS


def shortened(text: str) -> str:
    return text[:SHOWN_CHARS] + ("..." if len(text) > SHOWN_CHARS else "")


def gives_letter(keys: str) -> bool:
    """Whether an input method would take these keys for a word of its own."""
    *held, key = split(keys)
    return len(key) == 1 and set(held) <= {"shift"}


def split(combo: str) -> list[str]:
    """The keys of ``ctrl+shift+s``; a ``+`` at the end is the plus key itself."""
    if combo.endswith("+"):
        combo = combo[:-1].rstrip("+") + "+plus"
    return [part.strip() for part in combo.split("+") if part.strip()]
