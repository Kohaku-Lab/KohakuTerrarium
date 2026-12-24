"""The pictures of a video: some of them, or all in a small copy (blocking)."""

import io
import math
from collections.abc import Iterator
from fractions import Fraction
from pathlib import Path
from typing import Any

from PIL import Image

from kohakuterrarium.core.given.played.recording import (
    NotPlayable,
    Recording,
    av,
    converts,
    opened,
    picture_of,
    sound_of,
)

# Of one video at most so much is played at once.
VIDEO_SECONDS = 3 * 60
VIDEO_BYTES = 8_000_000
FRAMES = 12
_FRAMES_PER_SECOND = 2
_FRAME_SIDE, _FRAME_QUALITY = 768, 80
_COPY_SIDE, _COPY_RATE = 640, 10
_SOUND_BITS, _MOST_BITS = 48_000, 1_200_000
_MILLISECOND = Fraction(1, 1000)


def _upright(frame: Any, side: int) -> Image.Image:
    """A frame as a picture no larger than ``side``, turned as the camera was held."""
    picture = frame.to_image()
    picture.thumbnail((side, side))
    turned = getattr(frame, "rotation", 0) % 360
    return picture.rotate(turned, expand=True) if turned else picture


def frames_of(
    path: Path, start: float, seconds: float, most: int = FRAMES
) -> list[tuple[float, bytes]]:
    """Up to ``most`` JPEG pictures, evenly spread, each with its time."""
    count = min(most, max(1, math.ceil(seconds * _FRAMES_PER_SECOND)))
    made: list[tuple[float, bytes]] = []
    with opened(path) as container:
        for number in range(count):
            wanted = start + seconds * (number + 0.5) / count
            if (found := _frame_at(container, wanted)) is None:
                continue
            jpeg = io.BytesIO()
            picture = _upright(found, _FRAME_SIDE).convert("RGB")
            picture.save(jpeg, "JPEG", quality=_FRAME_QUALITY)
            made.append((wanted, jpeg.getvalue()))
    if not made:
        raise NotPlayable(f"{path.name}: no picture in it")
    return made


def _frame_at(container: Any, wanted: float) -> Any:
    container.seek(max(0, int(wanted * 1_000_000)))
    found = None
    for frame in container.decode(picture_of(container)):
        found = frame
        if frame.time is None or frame.time >= wanted:
            break
    return found


def small_video(path: Path, about: Recording, start: float, seconds: float) -> bytes:
    """A part of it as MP4 that fits into a request; a small whole one as it is."""
    plain = about.codecs[:1] == ("h264",) and "mp4" in about.container.split(",")
    whole = (start, seconds) == (0, about.seconds)
    if plain and whole and about.size <= VIDEO_BYTES:
        return path.read_bytes()
    if not converts():
        raise NotPlayable(f"{path.name}: too long to be played")
    bits = min(_MOST_BITS, int(VIDEO_BYTES * 7 / max(seconds, 1)) - _SOUND_BITS)
    made = io.BytesIO()
    with opened(path) as container, av.open(made, "w", format="mp4") as out:
        _Copy(container, out, bits).write(start, seconds)
    return made.getvalue()


class _Copy:
    """Writes a part of one container into another."""

    def __init__(self, container: Any, out: Any, bits: int) -> None:
        self._from, self._out = container, out
        self._picture, self._sound = picture_of(container), sound_of(container)
        options = {"preset": "veryfast", "crf": "28"}
        limits = {"maxrate": str(bits), "bufsize": str(2 * bits)}
        self._video = out.add_stream(
            "libx264", rate=_COPY_RATE, options=options | limits
        )
        self._video.codec_context.pix_fmt = "yuv420p"
        self._video.codec_context.time_base = _MILLISECOND
        self._audio = None
        if self._sound is not None:
            self._audio = out.add_stream("aac", rate=44_100, layout="mono")
            self._audio.codec_context.bit_rate = _SOUND_BITS
        self._sized = False

    def write(self, start: float, seconds: float) -> None:
        self._from.seek(int(start * 1_000_000))
        shown = -1
        for frame in self._within(start, seconds):
            if isinstance(frame, av.AudioFrame):
                frame.pts = None
                self._out.mux(self._audio.encode(frame))
                continue
            at = max(0.0, (frame.time or 0.0) - start)
            if int(at * _COPY_RATE) == shown:
                continue
            shown = int(at * _COPY_RATE)
            self._show(frame, at)
        for track in filter(None, (self._video, self._audio)):
            if track is self._audio or self._sized:
                self._out.mux(track.encode(None))

    def _within(self, start: float, seconds: float) -> Iterator[Any]:
        tracks = [one for one in (self._picture, self._sound) if one is not None]
        ended: set[bool] = set()
        for frame in self._from.decode(*tracks):
            at, is_sound = frame.time or 0.0, isinstance(frame, av.AudioFrame)
            if at >= start + seconds:
                ended.add(is_sound)
                if len(ended) == len(tracks):
                    return
            elif at >= start:
                yield frame

    def _show(self, frame: Any, at: float) -> None:
        if getattr(frame, "rotation", 0) % 360:
            frame = av.VideoFrame.from_image(_upright(frame, _COPY_SIDE))
        made = self._video.codec_context
        if not self._sized:
            share = min(1.0, _COPY_SIDE / max(frame.width, frame.height))
            made.width = max(2, int(frame.width * share) // 2 * 2)
            made.height = max(2, int(frame.height * share) // 2 * 2)
            self._sized = True
        size = {"width": made.width, "height": made.height}
        small = frame.reformat(**size, format="yuv420p")
        small.pts, small.time_base = int(at * 1000), _MILLISECOND
        self._out.mux(self._video.encode(small))


__all__ = ["FRAMES", "VIDEO_BYTES", "VIDEO_SECONDS", "frames_of", "small_video"]
