"""Turns checked pictures into what the page draws (requires blocking).

It is the same as for KT's own looks: a leaning picture, a face, and one sheet of
frames for each loop with its size beside the leaning picture. What comes out is drawn
anew; nothing of the bytes that came in is in it.
"""

import colorsys
import io
import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from PIL import Image

from kohakuterrarium.looks.made.clip import Box, Clip
from kohakuterrarium.utils.platform.webp import has_webp

LEAN = 480
FACE = 96
FRAME = 440
# A sheet with many frames has smaller ones, so that a page can hold it.
SHEET_PIXELS = 8_000_000
# Pictures whose shapes differ by less than this were drawn on the same canvas.
SAME_SHAPE = 1.02
# No loop reaches higher than this, in sizes of the leaning picture.
TALLEST = 1.35
LANCZOS = Image.Resampling.LANCZOS


@dataclass(frozen=True)
class _Stand:
    """Where a figure stands on its canvas and how large it is, in parts of the canvas."""

    middle: float
    ground: float
    wide: float
    high: float

    @classmethod
    def of(cls, box: Box) -> "_Stand":
        left, top, right, bottom = box
        return cls((left + right) / 2, bottom, right - left, bottom - top)


def build(clips: Mapping[str, Clip]) -> tuple[dict[str, bytes], dict[str, Any]]:
    """The pictures by the names of their files, and ``color`` and ``loops`` for the page.

    ``still`` has to be among the clips. A loop drawn on the same canvas keeps the size
    and the place the figure has there beside ``still``; another one is made as large.
    """
    still = clips["still"]
    figure = _cut(still.frames[0], still.box)
    face = clips.get("face")
    head = _cut(face.frames[0], face.box) if face else _head(figure)
    pictures = {
        "still": _written(_in_square(figure, LEAN)),
        "face": _written(_in_square(head, FACE, middle=True)),
    }
    loops = {}
    for part, clip in clips.items():
        if part in ("still", "face"):
            continue
        stand = _Stand.of(still.box if _same_canvas(still, clip) else clip.box)
        pictures[part], loops[part] = _loop(clip, stand)
    ending = "webp" if has_webp() else "png"
    files = {f"{name}.{ending}": content for name, content in pictures.items()}
    return files, {"color": _color(figure), "loops": loops, "pictures": list(pictures)}


def _same_canvas(one: Clip, other: Clip) -> bool:
    shapes = [clip.size[0] / clip.size[1] for clip in (one, other)]
    return max(shapes) <= min(shapes) * SAME_SHAPE


def _cut(frame: Image.Image, box: Box) -> Image.Image:
    """The part ``box`` of a frame; beyond its edges nothing is drawn."""
    wide, high = frame.size
    left, top = round(box[0] * wide), round(box[1] * high)
    right, bottom = round(box[2] * wide), round(box[3] * high)
    return frame.crop((left, top, max(left + 1, right), max(top + 1, bottom)))


def _in_square(picture: Image.Image, side: int, *, middle: bool = False) -> Image.Image:
    """The picture as large as fits into a square, on its lower edge or in the middle."""
    scale = side / max(picture.size)
    wide, high = (max(1, round(length * scale)) for length in picture.size)
    square = Image.new("RGBA", (side, side))
    top = (side - high) // 2 if middle else side - high
    square.paste(picture.resize((wide, high), LANCZOS), ((side - wide) // 2, top))
    return square


def _head(figure: Image.Image) -> Image.Image:
    """The upper part of a figure that is taller than wide, else all of it."""
    return figure.crop((0, 0, figure.width, min(figure.size)))


def _loop(clip: Clip, stand: _Stand) -> tuple[bytes, dict[str, Any]]:
    """The sheet of a loop, and what the page has to know to draw it."""
    left, top, right, _ = clip.box
    half = max(stand.middle - left, right - stand.middle)
    # A loop that is wholly below the ground of the still picture keeps a line of it.
    top = min(top, stand.ground - 0.01)
    box = (stand.middle - half, top, stand.middle + half, stand.ground)
    canvas_wide, canvas_high = clip.size
    unit = max(stand.wide * canvas_wide, stand.high * canvas_high)
    wide = 2 * half * canvas_wide / unit
    high = (stand.ground - top) * canvas_high / unit
    shrink = min(1, TALLEST / high)

    count = len(clip.frames)
    frames = [_cut(frame, box) for frame in clip.frames]
    side = min(FRAME, math.isqrt(SHEET_PIXELS // count), max(frames[0].size))
    longest = max(wide, high)
    size = (max(1, round(side * wide / longest)), max(1, round(side * high / longest)))
    columns = math.ceil(math.sqrt(count))
    sheet = Image.new("RGBA", (columns * size[0], -(-count // columns) * size[1]))
    for at, frame in enumerate(frames):
        place = (at % columns * size[0], at // columns * size[1])
        sheet.paste(frame.resize(size, LANCZOS), place)
    height = round(high * shrink, 3)
    said = {
        "columns": columns,
        "ms": clip.ms,
        "width": round(wide * shrink, 3),
        "height": height,
        "tall": height,
    }
    return _written(sheet, quality=78), said


def _color(figure: Image.Image) -> str:
    """A quiet dark tone of the figure, for behind its face."""
    red, green, blue, seen = (
        figure.convert("RGBa").resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    )
    parts = [min(1.0, value / max(seen, 1)) for value in (red, green, blue)]
    hue, _, strong = colorsys.rgb_to_hls(*parts)
    tone = colorsys.hls_to_rgb(hue, 0.34, min(strong, 0.4))
    return "#" + "".join(f"{round(value * 255):02x}" for value in tone)


def _written(picture: Image.Image, quality: int = 86) -> bytes:
    """The picture as WebP, or as PNG where Pillow has no WebP."""
    out = io.BytesIO()
    if has_webp():
        picture.save(out, "WEBP", quality=quality, method=4)
    else:
        picture.save(out, "PNG")
    return out.getvalue()


__all__ = ["build"]
