"""The pictures of a video: some of them, or all in a small copy (blocking)."""

import io
import math
from pathlib import Path

from kohakuterrarium.core.given.played.converter.here import converts
from kohakuterrarium.core.given.played.converter.protocol import COPY_SOUND_BITS
from kohakuterrarium.core.given.played.facts import converter_for
from kohakuterrarium.core.given.played.heads.mp4 import CONTAINER as MP4
from kohakuterrarium.core.given.played.recording import NotPlayable, Recording
from kohakuterrarium.utils.file.atomic import read_all

# Of one video at most so much is sent at once.
VIDEO_BYTES = 8_000_000
FRAMES = 12
_FRAMES_PER_SECOND = 2
_FRAME_SIDE, _FRAME_QUALITY = 768, 80
_MOST_BITS = 1_200_000
# What services take as it is, where nothing here makes it smaller.
_WHOLE = {MP4: "video/mp4", "webm": "video/webm"}


def frames_of(
    path: Path, start: float, seconds: float, most: int = FRAMES
) -> list[tuple[float, bytes]]:
    """Up to ``most`` JPEG pictures, evenly spread, each with its time."""
    count = min(most, max(1, math.ceil(seconds * _FRAMES_PER_SECOND)))
    times = [start + seconds * (number + 0.5) / count for number in range(count)]
    made: list[tuple[float, bytes]] = []
    for at, picture in converter_for(path).pictures(path, times, _FRAME_SIDE):
        jpeg = io.BytesIO()
        picture.convert("RGB").save(jpeg, "JPEG", quality=_FRAME_QUALITY)
        made.append((at, jpeg.getvalue()))
    if not made:
        raise NotPlayable(f"{path.name}: no picture in it")
    return made


def small_video(
    path: Path, about: Recording, start: float, seconds: float
) -> tuple[bytes, str]:
    """A part of it that fits into a request, and its media type; a small whole one as
    it is."""
    whole = (start, seconds) == (0, about.seconds)
    if whole and about.size <= VIDEO_BYTES and (kind := _as_it_is(about)):
        return read_all(path), kind
    bits = min(_MOST_BITS, int(VIDEO_BYTES * 7 / max(seconds, 1)) - COPY_SOUND_BITS)
    return converter_for(path).mp4(path, start, seconds, bits), "video/mp4"


def _as_it_is(about: Recording) -> str:
    if about.codecs[:1] == ("h264",) and "mp4" in about.container.split(","):
        return "video/mp4"
    return "" if converts() else _WHOLE.get(about.container, "")


__all__ = ["FRAMES", "VIDEO_BYTES", "frames_of", "small_video"]
