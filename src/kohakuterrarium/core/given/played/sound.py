"""The sound of a recording: measured, and made so that services take it (blocking)."""

import io
import math
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.core.given.played.recording import (
    NotPlayable,
    Recording,
    av,
    converts,
    opened,
    sound_of,
)

# Of one sound at most so much is played at once; the rest with ``read`` and an offset.
SOUND_SECONDS = 20 * 60
SOUND_BYTES = 8_000_000
# A longer WAV goes as MP3, a tenth of its size.
_WAV_BYTES = 2_000_000
_BIT_RATES = (128_000, 96_000, 64_000, 48_000, 32_000)
_STEREO_FROM, _FULL_FROM = 96_000, 64_000
# What the filter says of silence and of less than half a second.
_SILENCE = -69.9


@dataclass(frozen=True)
class Loudness:
    """How loud a sound is; None for what is silent or too short to tell."""

    lufs: float | None
    peak: float | None


def _frames(container: Any, start: float, seconds: float) -> Iterator[Any]:
    track = sound_of(container)
    if track is None:
        raise NotPlayable("no sound")
    if start:
        container.seek(int(start * 1_000_000))
    for frame in container.decode(track):
        at = frame.time or 0.0
        if at >= start + seconds:
            return
        if at + frame.samples / frame.sample_rate > start:
            yield frame


class _Meter:
    """Measures by EBU R 128 what is fed to it."""

    def __init__(self, track: Any) -> None:
        self._graph = av.filter.Graph()
        source = self._graph.add_abuffer(template=track)
        meter = self._graph.add("ebur128", "peak=true:metadata=1")
        source.link_to(meter)
        meter.link_to(self._graph.add("abuffersink"))
        self._graph.configure()
        self._said: dict[str, str] = {}

    def feed(self, frame: Any) -> None:
        """Take a frame, or None at the end."""
        self._graph.push(frame)
        while True:
            try:
                self._said = dict(self._graph.pull().metadata) or self._said
            except (av.BlockingIOError, av.EOFError):
                return

    def read(self) -> Loudness:
        lufs = float(self._said.get("lavfi.r128.I", "nan"))
        peaks = [
            float(value)
            for name, value in self._said.items()
            if name.startswith("lavfi.r128.true_peaks_ch")
        ]
        peak = max(peaks, default=0.0)
        return Loudness(
            lufs if lufs > _SILENCE else None,
            20 * math.log10(peak) if peak > 0 else None,
        )


def loudness_of(path: Path, start: float, seconds: float) -> Loudness | None:
    """How loud a part of it is; None where that cannot be measured."""
    if not converts():
        return None
    try:
        with opened(path) as container:
            meter = None
            for frame in _frames(container, start, seconds):
                meter = meter or _Meter(sound_of(container))
                meter.feed(frame)
            if meter is None:
                return None
            meter.feed(None)
            return meter.read()
    except (NotPlayable, ValueError):
        return None


def playable_sound(
    path: Path, about: Recording, start: float, seconds: float
) -> tuple[bytes, str]:
    """A part of its sound as ``mp3`` or ``wav``; a small whole one stays as it is."""
    kind = _as_it_is(about)
    if kind and (start, seconds) == (0, about.seconds):
        return path.read_bytes(), kind
    if not converts():
        raise NotPlayable(f"{path.name}: too long to be played")
    return _as_mp3(path, start, seconds), "mp3"


def _as_it_is(about: Recording) -> str:
    if about.container == "mp3" and about.size <= SOUND_BYTES:
        return "mp3"
    plain = about.codecs == ("pcm_s16le",) and about.channels <= 2
    limit = _WAV_BYTES if converts() else SOUND_BYTES
    return "wav" if about.container == "wav" and plain and about.size <= limit else ""


def _as_mp3(path: Path, start: float, seconds: float) -> bytes:
    fits = SOUND_BYTES * 8 / max(seconds, 1)
    bits = next((rate for rate in _BIT_RATES if rate <= fits), _BIT_RATES[-1])
    made = io.BytesIO()
    with opened(path) as container, av.open(made, "w", format="mp3") as out:
        heard = sound_of(container)
        channels = heard.codec_context.channels if heard else 1
        track = out.add_stream(
            "libmp3lame",
            rate=44_100 if bits >= _FULL_FROM else 24_000,
            layout="stereo" if channels > 1 and bits >= _STEREO_FROM else "mono",
        )
        track.codec_context.bit_rate = bits
        for frame in _frames(container, start, seconds):
            frame.pts = None
            out.mux(track.encode(frame))
        out.mux(track.encode(None))
    return made.getvalue()


__all__ = [
    "SOUND_BYTES",
    "SOUND_SECONDS",
    "Loudness",
    "loudness_of",
    "playable_sound",
]
