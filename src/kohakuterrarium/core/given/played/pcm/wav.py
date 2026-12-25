"""A plain WAV, read and cut without a converter (blocking)."""

import io
import wave
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from kohakuterrarium.core.given.played.pcm.meter import measured
from kohakuterrarium.core.given.played.recording import (
    Loudness,
    NeedsConverter,
    NotPlayable,
)
from kohakuterrarium.utils.deferred import deferred_module

np = deferred_module("numpy")

_SAMPLE_BYTES, _FULL = 2, 32_768
# Speech stays clear down to this rate.
_LEAST_RATE = 11_025
_MOST_SLOWER = 4
# Half the length of the filter before samples are left out, for each that is.
_FILTER = 24


def is_plain(path: Path) -> bool:
    """Whether it is a WAV of 16 bit samples in one or two channels."""
    try:
        with wave.open(str(path), "rb") as file:
            return file.getsampwidth() == _SAMPLE_BYTES and file.getnchannels() <= 2
    except (OSError, EOFError, wave.Error):
        return False


class PlainWav:
    """What a converter does, as far as a plain WAV needs none."""

    def samples(
        self, path: Path, start: float, seconds: float
    ) -> Iterator[tuple[int, Any]]:
        try:
            with wave.open(str(path), "rb") as file:
                rate, channels = file.getframerate(), file.getnchannels()
                file.setpos(min(round(start * rate), file.getnframes()))
                left = round(seconds * rate)
                while left > 0 and (raw := file.readframes(min(rate, left))):
                    whole = len(raw) // (_SAMPLE_BYTES * channels)
                    read = np.frombuffer(raw, "<i2", whole * channels)
                    left -= whole
                    yield rate, read.reshape(whole, channels).T / _FULL
        except (OSError, EOFError, wave.Error) as error:
            raise NotPlayable(f"{path.name}: {error}") from error

    def loudness(self, path: Path, start: float, seconds: float) -> Loudness | None:
        return measured(self.samples(path, start, seconds))

    def smaller(self, path: Path, start: float, seconds: float, most: int) -> bytes:
        """A part as a WAV of at most ``most`` bytes: whole, in mono, or in mono with
        fewer samples; :class:`NeedsConverter` when that is not enough."""
        pieces = list(self.samples(path, start, seconds))
        if not pieces:
            raise NotPlayable(f"{path.name}: nothing in this part")
        rate = pieces[0][0]
        sound = np.concatenate([piece for _, piece in pieces], axis=1)
        if sound.size * _SAMPLE_BYTES <= most:
            return _written(sound, rate)
        sound = sound.mean(axis=0, keepdims=True)
        for slower in range(1, _MOST_SLOWER + 1):
            if rate / slower < _LEAST_RATE:
                break
            if sound.size // slower * _SAMPLE_BYTES <= most:
                return _written(_slower(sound, slower), rate // slower)
        raise NeedsConverter(f"{path.name}: too long to play without a converter")


def _slower(sound: Any, by: int) -> Any:
    """Each ``by``-th sample, without the tones that are too high for that."""
    if by == 1:
        return sound
    half = _FILTER * by
    at = np.arange(-half, half + 1)
    low = np.sinc(at / by * 0.9) * np.hanning(2 * half + 3)[1:-1]
    return np.convolve(sound[0], low / low.sum(), "same")[None, ::by]


def _written(sound: Any, rate: int) -> bytes:
    out = io.BytesIO()
    whole = np.clip(np.round(sound.T * _FULL), -_FULL, _FULL - 1).astype("<i2")
    with wave.open(out, "wb") as file:
        file.setnchannels(sound.shape[0])
        file.setsampwidth(_SAMPLE_BYTES)
        file.setframerate(rate)
        file.writeframes(whole.tobytes())
    return out.getvalue()


__all__ = ["PlainWav", "is_plain"]
