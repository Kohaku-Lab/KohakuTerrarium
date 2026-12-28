"""One picture that nobody has checked, read into small frames (requires blocking)."""

import io
import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, UnidentifiedImageError

from kohakuterrarium.looks.made.faults import LookFault
from kohakuterrarium.looks.made.limits import FRAMES, PICTURE_BYTES, PIXELS, SIDE
from kohakuterrarium.utils.file.atomic import write_atomic
from kohakuterrarium.utils.platform.webp import has_webp

FORMATS = ("PNG", "WEBP", "GIF")
# The longest side of a frame that is kept.
KEPT_SIDE = 480
# All kept frames together; those of a long clip are smaller.
KEPT_PIXELS = 24_000_000
# A page draws a new frame no sooner than this.
STEP_MS = 55
# A frame that says it is shorter than this stays as long as browsers show it.
LEAST_MS = 11
USUAL_MS = 100
LONGEST_MS = 10_000
# Weaker than this a pixel is not seen.
SEEN = 16

Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class Clip:
    """The frames of a picture and how long each stays.

    ``size`` is that of the picture as it was, ``box`` where something is drawn in any
    frame, in parts of it from 0 to 1.
    """

    frames: list[Image.Image]
    ms: list[int]
    size: tuple[int, int]
    box: Box
    is_opaque: bool = False


def read_clip(content: bytes, *, moves: bool = True) -> Clip:
    """The picture in ``content``, only its first frame unless it ``moves``.

    Raises :class:`LookFault`.
    """
    if len(content) > PICTURE_BYTES:
        raise LookFault("heavy")
    try:
        with Image.open(io.BytesIO(content), formats=FORMATS) as image:
            return _frames_of(image, moves)
    except UnidentifiedImageError as exc:
        is_webp = content[:4] == b"RIFF" and content[8:12] == b"WEBP"
        lacks = is_webp and not has_webp()
        raise LookFault("no_webp" if lacks else "not_picture") from exc
    except Image.DecompressionBombError as exc:
        raise LookFault("wide") from exc
    except LookFault:
        raise
    except Exception as exc:  # noqa: BLE001 - what a damaged file does to its reader
        raise LookFault("broken") from exc


def _frames_of(image: Image.Image, moves: bool) -> Clip:
    width, height = image.size
    if max(width, height) > SIDE:
        raise LookFault("wide")
    # An animated PNG can begin with a picture for programs that do not move it.
    first = 1 if moves and image.info.get("default_image") else 0
    count = getattr(image, "n_frames", 1) if moves else 1
    if count - first > FRAMES:
        raise LookFault("long")
    if width * height * count > PIXELS:
        raise LookFault("too_much")
    fits = math.sqrt(KEPT_PIXELS / (width * height * count))
    scale = min(1, KEPT_SIDE / max(width, height), fits)
    small = (max(1, round(width * scale)), max(1, round(height * scale)))
    frames: list[Image.Image] = []
    ms: list[int] = []
    seen = Image.new("L", small)
    is_opaque = False
    for at in range(first, max(count, first + 1)):
        image.seek(at)
        frame = image.convert("RGBA")
        stays = _stays(image.info.get("duration", 0))
        if frame.size != small:
            frame = frame.resize(small, Image.Resampling.LANCZOS)
        drawn = frame.getchannel("A")
        if at == first:
            is_opaque = drawn.getextrema()[0] > 250
        seen = ImageChops.lighter(seen, drawn)
        if ms and ms[-1] < STEP_MS:
            ms[-1] += stays
        else:
            frames.append(frame)
            ms.append(stays)
    box = seen.point(lambda alpha: 255 * (alpha > SEEN)).getbbox()
    if box is None:
        raise LookFault("empty")
    left, top, right, bottom = box
    part = (left / small[0], top / small[1], right / small[0], bottom / small[1])
    return Clip(frames, ms, (width, height), part, is_opaque)


def _stays(said: float) -> int:
    ms = round(said or 0)
    return USUAL_MS if ms < LEAST_MS else min(ms, LONGEST_MS)


def save_frames(path: Path, clip: Clip) -> dict[str, Any]:
    """Write the frames as one picture; the answer is what ``load_frames`` needs."""
    wide, high = clip.frames[0].size
    count = len(clip.frames)
    columns = math.ceil(math.sqrt(count))
    sheet = Image.new("RGBA", (columns * wide, -(-count // columns) * high))
    for at, frame in enumerate(clip.frames):
        sheet.paste(frame, (at % columns * wide, at // columns * high))
    out = io.BytesIO()
    sheet.save(out, "PNG", compress_level=1)
    write_atomic(path, out.getvalue())
    return {
        "frame": [wide, high],
        "columns": columns,
        "ms": clip.ms,
        "size": clip.size,
        "box": clip.box,
    }


def load_frames(path: Path, said: Mapping[str, Any]) -> Clip:
    """The clip that ``save_frames`` wrote to ``path``."""
    wide, high = said["frame"]
    with Image.open(path, formats=("PNG",)) as image:
        sheet = image.convert("RGBA")
    frames = []
    for at in range(len(said["ms"])):
        left, top = at % said["columns"] * wide, at // said["columns"] * high
        frames.append(sheet.crop((left, top, left + wide, top + high)))
    return Clip(frames, said["ms"], tuple(said["size"]), tuple(said["box"]))


__all__ = ["Box", "Clip", "load_frames", "read_clip", "save_frames"]
