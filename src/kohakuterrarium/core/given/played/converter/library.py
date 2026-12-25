"""The converter in the library PyAV, which has FFmpeg in it."""

import io
from collections.abc import Iterator
from contextlib import contextmanager
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.given.played.converter.protocol import (
    COPY_PRESET,
    COPY_QUALITY,
    COPY_RATE,
    COPY_SIDE,
    COPY_SOUND_BITS,
    FORMATS,
)
from kohakuterrarium.core.given.played.pcm.meter import measured
from kohakuterrarium.core.given.played.recording import (
    Loudness,
    NeedsConverter,
    NotPlayable,
    Recording,
)
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from PIL import Image

logger = get_logger(__name__)

av = deferred_module("av")
np = deferred_module("numpy")

_MILLION = 1_000_000
_MILLISECOND = Fraction(1, 1000)

_BASS = frozenset({"LFE", "LFE2"})
_BEHIND = frozenset({"BL", "BR", "BC", "SL", "SR"})


def _sound_of(container: Any) -> Any:
    """Its first sound track, or None."""
    return next(iter(container.streams.audio), None)


def _picture_of(container: Any) -> Any:
    """Its first moving picture, or None; the cover of a song is none."""
    covers = av.stream.Disposition.attached_pic
    tracks = (s for s in container.streams.video if not s.disposition & covers)
    return next((s for s in tracks if s.codec_context.width), None)


def _counted(container: Any, track: Any) -> float:
    end = 0.0
    for packet in container.demux(track):
        if packet.pts is not None:
            end = max(
                end, float((packet.pts + (packet.duration or 0)) * track.time_base)
            )
    return end


def _sounding(container: Any, start: float, seconds: float) -> Iterator[Any]:
    track = _sound_of(container)
    if track is None:
        raise NotPlayable("no sound")
    if start:
        container.seek(int(start * _MILLION))
    for frame in container.decode(track):
        at = frame.time or 0.0
        if at >= start + seconds:
            return
        if at + frame.samples / frame.sample_rate > start:
            yield frame


def _numbers(container: Any, start: float, seconds: float) -> Iterator[tuple[int, Any]]:
    """The sound of a part as numbers from -1 to 1, a row per channel, with its rate."""
    plain, held, count = None, [], 0
    for frame in _sounding(container, start, seconds):
        at, rate = frame.time or 0.0, frame.sample_rate
        plain = plain or av.AudioResampler("fltp", frame.layout, rate)
        frame.pts = None
        first = max(0, round((start - at) * rate))
        last = round((start + seconds - at) * rate)
        for one in plain.resample(frame):
            piece = one.to_ndarray()[:, first:last]
            held.append(piece)
            count += piece.shape[1]
        if count >= rate:
            yield rate, np.concatenate(held, axis=1)
            held, count = [], 0
    if count:
        yield rate, np.concatenate(held, axis=1)


def _picture_at(container: Any, wanted: float) -> Any:
    container.seek(max(0, int(wanted * _MILLION)))
    found = None
    for frame in container.decode(_picture_of(container)):
        found = frame
        if frame.time is None or frame.time >= wanted:
            break
    return found


def _upright(frame: Any, side: int) -> "Image.Image":
    """A frame as a picture no larger than ``side``, turned as the camera was held."""
    picture = frame.to_image()
    picture.thumbnail((side, side))
    turned = getattr(frame, "rotation", 0) % 360
    return picture.rotate(turned, expand=True) if turned else picture


class LibraryConverter:
    """``broken`` once the library is there and cannot be loaded."""

    def __init__(self) -> None:
        self.broken = False

    @contextmanager
    def _opened(self, path: Path) -> Iterator[Any]:
        """The file for reading; :class:`NotPlayable` for what goes wrong with it."""
        try:
            faults = (av.FFmpegError, UnicodeError)
        except ImportError as error:
            self.broken = True
            logger.warning("PyAV cannot be loaded", error=str(error))
            raise NeedsConverter(f"{path.name}: {error}") from error
        try:
            options = {"format_whitelist": FORMATS}
            with av.open(str(path), options=options) as container:
                yield container
        except faults as error:
            raise NotPlayable(f"{path.name}: {error}") from error
        except (AttributeError, TypeError) as error:
            # A PyAV of another version lacks something or takes it otherwise.
            logger.warning("PyAV cannot do this", version=av.__version__, exc_info=True)
            raise NotPlayable(f"{path.name}: {error}") from error

    def about(self, path: Path) -> Recording:
        with self._opened(path) as container:
            sound, picture = _sound_of(container), _picture_of(container)
            tracks = [track for track in (picture, sound) if track is not None]
            if not tracks:
                raise NotPlayable(f"{path.name}: neither sound nor picture")
            seconds = container.duration / _MILLION if container.duration else 0.0
            if seconds <= 0:
                # What a browser records says nothing of its length.
                seconds = _counted(container, tracks[0])
            return Recording(
                seconds=seconds,
                size=path.stat().st_size,
                container=container.format.name,
                codecs=tuple(track.codec_context.name for track in tracks),
                channels=sound.codec_context.channels if sound else 0,
                rate=sound.codec_context.sample_rate if sound else 0,
                width=picture.codec_context.width if picture else 0,
                height=picture.codec_context.height if picture else 0,
            )

    def samples(
        self, path: Path, start: float, seconds: float
    ) -> Iterator[tuple[int, Any]]:
        with self._opened(path) as container:
            yield from _numbers(container, start, seconds)

    def loudness(self, path: Path, start: float, seconds: float) -> Loudness | None:
        with self._opened(path) as container:
            track = _sound_of(container)
            weights = _weights_of(track.codec_context.layout) if track else []
            return measured(_numbers(container, start, seconds), weights)

    def mp3(
        self, path: Path, start: float, seconds: float, bits: int, rate: int, wide: bool
    ) -> bytes:
        made = io.BytesIO()
        with self._opened(path) as container, av.open(made, "w", format="mp3") as out:
            layout = "stereo" if wide else "mono"
            track = out.add_stream("libmp3lame", rate=rate, layout=layout)
            track.codec_context.bit_rate = bits
            for frame in _sounding(container, start, seconds):
                frame.pts = None
                out.mux(track.encode(frame))
            out.mux(track.encode(None))
        return made.getvalue()

    def pictures(
        self, path: Path, times: list[float], side: int
    ) -> "list[tuple[float, Image.Image]]":
        with self._opened(path) as container:
            if _picture_of(container) is None:
                return []
            found = ((at, _picture_at(container, at)) for at in times)
            return [(at, _upright(one, side)) for at, one in found if one is not None]

    def mp4(self, path: Path, start: float, seconds: float, bits: int) -> bytes:
        made = io.BytesIO()
        with self._opened(path) as container, av.open(made, "w", format="mp4") as out:
            _Copy(container, out, bits).write(start, seconds)
        return made.getvalue()


def _weights_of(layout: Any) -> list[float]:
    """How much each channel counts for the loudness."""
    names = [channel.name for channel in layout.channels]
    return [0.0 if n in _BASS else 1.41 if n in _BEHIND else 1.0 for n in names]


class _Copy:
    """Writes a part of one container into another."""

    def __init__(self, container: Any, out: Any, bits: int) -> None:
        self._from, self._out = container, out
        self._picture, self._sound = _picture_of(container), _sound_of(container)
        options = {"preset": COPY_PRESET, "crf": COPY_QUALITY}
        limits = {"maxrate": str(bits), "bufsize": str(2 * bits)}
        self._video = out.add_stream(
            "libx264", rate=COPY_RATE, options=options | limits
        )
        self._video.codec_context.pix_fmt = "yuv420p"
        self._video.codec_context.time_base = _MILLISECOND
        self._audio = None
        if self._sound is not None:
            self._audio = out.add_stream("aac", rate=44_100, layout="mono")
            self._audio.codec_context.bit_rate = COPY_SOUND_BITS
        self._sized = False

    def write(self, start: float, seconds: float) -> None:
        self._from.seek(int(start * _MILLION))
        shown = -1
        for frame in self._within(start, seconds):
            if isinstance(frame, av.AudioFrame):
                frame.pts = None
                self._out.mux(self._audio.encode(frame))
                continue
            at = max(0.0, (frame.time or 0.0) - start)
            if int(at * COPY_RATE) == shown:
                continue
            shown = int(at * COPY_RATE)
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
            frame = av.VideoFrame.from_image(_upright(frame, COPY_SIDE))
        made = self._video.codec_context
        if not self._sized:
            share = min(1.0, COPY_SIDE / max(frame.width, frame.height))
            made.width = max(2, int(frame.width * share) // 2 * 2)
            made.height = max(2, int(frame.height * share) // 2 * 2)
            self._sized = True
        size = {"width": made.width, "height": made.height}
        small = frame.reformat(**size, format="yuv420p")
        small.pts, small.time_base = int(at * 1000), _MILLISECOND
        self._out.mux(self._video.encode(small))


__all__ = ["LibraryConverter"]
