"""The converter in the library PyAV, which has FFmpeg in it."""

import io
import math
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

# EBU R 128: blocks of 400 ms, a new one each 100 ms, weighted by ITU-R BS.1770.
_METER_RATE = 48_000
_METER_STEP = _METER_RATE // 10
_STEPS_OF_A_BLOCK = 4
_K_WEIGHTING = (
    ((1.53512485958697, -2.69169618940638, 1.19839281085285), (1.0, -2.0, 1.0)),
    (
        (1.0, -1.69065929318241, 0.73248077421585),
        (1.0, -1.99004745483398, 0.99007225036621),
    ),
)
# Samples weighted at once, and with those before them that still sound in them.
_PIECE = _METER_RATE
_PIECE_AND_PAST = 65_536
_SILENCE = -70.0
_RELATIVE_GATE = 0.1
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

    def loudness(self, path: Path, start: float, seconds: float) -> Loudness | None:
        with self._opened(path) as container:
            meter = None
            for frame in _sounding(container, start, seconds):
                meter = meter or _Meter(_sound_of(container))
                meter.feed(frame)
            if meter is None:
                return None
            meter.feed(None)
            return meter.read()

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


class _Chain:
    """Filters one after the other; gives what comes out as arrays, a row per channel."""

    def __init__(self, track: Any, *filters: tuple[str, str]) -> None:
        self._graph = av.filter.Graph()
        last = self._graph.add_abuffer(template=track)
        for name, options in (*filters, ("abuffersink", "")):
            following = self._graph.add(name, options or None)
            last.link_to(following)
            last = following
        self._graph.configure()

    def feed(self, frame: Any) -> Iterator[Any]:
        """What comes out for a frame, or for None at the end."""
        self._graph.push(frame)
        while True:
            try:
                yield self._graph.pull()
            except (av.BlockingIOError, av.EOFError):
                return


class _Meter:
    """Measures by EBU R 128 what is fed to it."""

    def __init__(self, track: Any) -> None:
        self._pieces = _Chain(
            track,
            ("aformat", f"sample_fmts=dblp:sample_rates={_METER_RATE}"),
            ("asetnsamples", f"n={_PIECE}:p=0"),
        )
        self._finer = _Chain(
            track, ("aformat", f"sample_fmts=dblp:sample_rates={4 * _METER_RATE}")
        )
        above, below = (
            np.prod([np.fft.rfft(one, _PIECE_AND_PAST) for one in ends], axis=0)
            for ends in _K_WEIGHTING
        )
        self._weighting = above / below
        self._past: Any = None
        self._steps: list[float] = []
        self._peak = 0.0

    def feed(self, frame: Any) -> None:
        """Take a frame, or None at the end."""
        for piece in self._pieces.feed(frame):
            sound = self._weigh(piece.to_ndarray())
            whole = sound.shape[1] // _METER_STEP
            steps = sound[:, : whole * _METER_STEP].reshape(-1, whole, _METER_STEP)
            power = np.square(steps).mean(axis=2)
            self._steps.extend(_weights_of(piece.layout) @ power)
        for part in self._finer.feed(frame):
            self._peak = max(self._peak, float(np.abs(part.to_ndarray()).max()))

    def _weigh(self, piece: Any) -> Any:
        channels, samples = piece.shape
        if self._past is None:
            self._past = np.zeros((channels, _PIECE_AND_PAST - _PIECE))
        sound = np.concatenate([self._past, piece], axis=1)
        self._past = sound[:, samples:]
        there = np.fft.rfft(sound, _PIECE_AND_PAST) * self._weighting
        weighted = np.fft.irfft(there, _PIECE_AND_PAST)
        return weighted[:, sound.shape[1] - samples : sound.shape[1]]

    def read(self) -> Loudness:
        peak = 20 * math.log10(self._peak) if self._peak > 0 else None
        if len(self._steps) < _STEPS_OF_A_BLOCK:
            return Loudness(None, peak)
        blocks = np.convolve(
            self._steps, np.full(_STEPS_OF_A_BLOCK, 1 / _STEPS_OF_A_BLOCK), "valid"
        )
        loud = blocks[blocks > _power_of(_SILENCE)]
        if loud.size:
            loud = loud[loud > loud.mean() * _RELATIVE_GATE]
        return Loudness(_lufs_of(float(loud.mean())) if loud.size else None, peak)


def _lufs_of(power: float) -> float:
    return 10 * math.log10(power) - 0.691


def _power_of(lufs: float) -> float:
    return 10 ** ((lufs + 0.691) / 10)


def _weights_of(layout: Any) -> Any:
    names = [channel.name for channel in layout.channels]
    return np.array(
        [0.0 if n in _BASS else 1.41 if n in _BEHIND else 1.0 for n in names]
    )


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
