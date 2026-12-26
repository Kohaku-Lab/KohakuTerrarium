"""Recordings: a WAV file in the memory, looked at and cut."""

import io
import wave
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.utils.deferred import deferred_module

np = deferred_module("numpy")

RATE = 16_000
# A step in which the loudness is looked at.
_STEP = RATE // 50
# The loudest step of a recording in which nobody speaks, of 1.
_SILENT = 0.002


@dataclass(frozen=True)
class Sound:
    """A WAV file, 16 bit with one channel; :data:`RATE` samples in a second for what a
    page records."""

    data: bytes

    @classmethod
    def of(cls, samples: Any, rate: int = RATE) -> "Sound":
        """The file of ``samples``, whole numbers of 16 bit."""
        kept = io.BytesIO()
        with wave.open(kept, "wb") as file:
            file.setnchannels(1)
            file.setsampwidth(2)
            file.setframerate(rate)
            file.writeframes(np.asarray(samples, dtype="<i2").tobytes())
        return cls(kept.getvalue())

    @cached_property
    def _read(self) -> tuple[int, bytes]:
        try:
            with wave.open(io.BytesIO(self.data)) as file:
                if file.getnchannels() != 1 or file.getsampwidth() != 2:
                    raise InvalidRequestError(
                        "The recording must have one channel and 16 bit"
                    )
                return file.getframerate(), file.readframes(file.getnframes())
        except (wave.Error, EOFError) as exc:
            raise InvalidRequestError("The recording is no WAV file") from exc

    @property
    def rate(self) -> int:
        return self._read[0]

    @cached_property
    def samples(self) -> Any:
        """The samples as an array of 16 bit numbers."""
        frames = self._read[1]
        return np.frombuffer(frames[: len(frames) // 2 * 2], dtype="<i2")

    @property
    def seconds(self) -> float:
        return len(self.samples) / self.rate

    @cached_property
    def _loudness(self) -> Any:
        """How loud each step is, from 0 to 1."""
        steps = len(self.samples) // _STEP
        if not steps:
            return np.zeros(1)
        parts = self.samples[: steps * _STEP].reshape(steps, _STEP) / 32768.0
        return np.sqrt((parts**2).mean(axis=1))

    @property
    def is_silent(self) -> bool:
        """Whether nothing can be heard at all, as with a microphone that is off."""
        return float(self._loudness.max()) < _SILENT

    def cut(self, longest_s: float) -> Iterator["Sound"]:
        """The recording in parts of at most ``longest_s`` seconds, each ending where it
        is quietest in its last quarter."""
        most, quiet = int(longest_s * self.rate) // _STEP, self._loudness
        at = 0
        while len(quiet) - at > most:
            window = quiet[at + most * 3 // 4 : at + most]
            end = at + most * 3 // 4 + int(_smooth(window).argmin())
            yield Sound.of(self.samples[at * _STEP : end * _STEP], self.rate)
            at = end
        yield self if at == 0 else Sound.of(self.samples[at * _STEP :], self.rate)


def _smooth(loudness: Any) -> Any:
    """The mean over a third of a second: a pause and not the gap inside a word."""
    width = min(15, len(loudness))
    return np.convolve(loudness, np.ones(width) / width, mode="same")


__all__ = ["RATE", "Sound"]
