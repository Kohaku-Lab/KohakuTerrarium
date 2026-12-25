"""Pictures of the seat, and the words that can be read on it."""

import io
import threading
import time
from collections.abc import Callable
from typing import Any

from PIL import Image, ImageChops, ImageGrab

from kohakuterrarium.computer.shared.picture import draw_pointer, for_a_person
from kohakuterrarium.computer.shared.quality import VIEW_QUALITY

PNG_LEVEL = 1
# Windows does not tell of a change: a moving screen is looked at often, a still one less.
MOVING_S, STILL_EVERY_S, MOVING_EVERY_S = 1.0, 0.1, 0.02

Box = tuple[int, int, int, int]
Grab = Callable[[Box], Image.Image]
Read = Callable[[Image.Image, int, int], list[dict[str, Any]]]


def grab(box: Box) -> Image.Image:
    """What the seat shows in ``box`` (left, top, width, height)."""
    left, top, width, height = box
    return ImageGrab.grab((left, top, left + width, top + height))


class Eyes:
    """Looks at the screen of the seat; remembers the last view it gave."""

    def __init__(self, devices, read: Read, grab: Grab = grab) -> None:
        self._devices = devices
        self._read = read
        self._grab = grab
        self._last: Image.Image | None = None
        self._changed = 0.0

    def image(self, region: Box | None = None, pointer: bool = False) -> Image.Image:
        box = tuple(region) if region else (0, 0, *self._devices.size)
        image = self._grab(box).convert("RGB")
        if pointer:
            x, y = self._devices.position()
            draw_pointer(image, x - box[0], y - box[1])
        return image

    def png(self, region: Box | None = None, pointer: bool = True) -> bytes:
        out = io.BytesIO()
        self.image(region, pointer).save(out, "PNG", compress_level=PNG_LEVEL)
        return out.getvalue()

    def view(
        self,
        hurried: threading.Event,
        fresh: bool = False,
        fit: tuple[int, int] | None = None,
        quality: int = VIEW_QUALITY,
        wait: float = 0.0,
    ) -> bytes | None:
        """The screen for a person, once it looks other than last time.

        ``None`` when it did not within ``wait`` seconds, or when it was ``hurried``.
        """
        until = time.monotonic() + wait
        while True:
            image, last = self.image(pointer=True), self._last
            now = time.monotonic()
            if last is None or last.size != image.size or _differ(last, image):
                self._last, self._changed, fresh = image, now, True
            if fresh:
                return for_a_person(image, fit, quality)
            still = now - self._changed > MOVING_S
            pause = min(until - now, STILL_EVERY_S if still else MOVING_EVERY_S)
            if pause <= 0 or hurried.wait(pause):
                return None

    def words(self, region: Box | None = None) -> list[dict[str, Any]]:
        """Each line of text that can be read, with the box it stands in."""
        left, top = region[:2] if region else (0, 0)
        return self._read(self.image(region), left, top)


def _differ(one: Image.Image, other: Image.Image) -> bool:
    return ImageChops.difference(one, other).getbbox() is not None
