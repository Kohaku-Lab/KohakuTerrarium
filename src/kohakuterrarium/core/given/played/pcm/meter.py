"""How loud a sound is by EBU R 128, from its samples (blocking)."""

import math
from collections.abc import Iterable, Sequence
from typing import Any

from kohakuterrarium.core.given.played.recording import Loudness
from kohakuterrarium.utils.deferred import deferred_module

np = deferred_module("numpy")

# Blocks of 400 ms, a new one each 100 ms, weighted by the two filters of ITU-R BS.1770,
# which are given for 48 kHz.
_STEPS_A_SECOND, _STEPS_OF_A_BLOCK = 10, 4
_WEIGHTED_AT = 48_000
_K_WEIGHTING = (
    ((1.53512485958697, -2.69169618940638, 1.19839281085285), (1.0, -2.0, 1.0)),
    (
        (1.0, -1.69065929318241, 0.73248077421585),
        (1.0, -1.99004745483398, 0.99007225036621),
    ),
)
_SILENCE = -70.0
_RELATIVE_GATE = 0.1
# The true peak lies between samples; so many are put in place of one.
_FINER = 4
_PEAK_PIECE, _BESIDE = 16_384, 64


class Meter:
    """Measures the pieces of a sound that are fed to it.

    ``weights`` says how much each channel counts, all alike without it.
    """

    def __init__(self, rate: int, weights: Sequence[float] = ()) -> None:
        self._rate = rate
        self._weights = weights
        self._step = max(1, round(rate / _STEPS_A_SECOND))
        self._size = _STEPS_A_SECOND * self._step
        # samples weighted at once, with those before them that still sound in them
        self._whole = 2 ** math.ceil(math.log2(self._size * 4 / 3))
        self._response = _weighting(rate, self._whole)
        self._past: Any = None
        self._waiting: Any = None
        self._steps: list[float] = []
        self._peak = 0.0

    def feed(self, sound: Any) -> None:
        """Take a piece, a row per channel."""
        if self._waiting is not None:
            sound = np.concatenate([self._waiting, sound], axis=1)
        end = sound.shape[1] // self._size * self._size
        for at in range(0, end, self._size):
            self._measure(sound[:, at : at + self._size])
        self._waiting = sound[:, end:]

    def read(self) -> Loudness:
        """What was measured; nothing is fed after it."""
        if self._waiting is not None and self._waiting.shape[1]:
            self._measure(self._waiting)
        peak = 20 * math.log10(self._peak) if self._peak > 0 else None
        if len(self._steps) < _STEPS_OF_A_BLOCK:
            return Loudness(None, peak)
        block = np.full(_STEPS_OF_A_BLOCK, 1 / _STEPS_OF_A_BLOCK)
        blocks = np.convolve(self._steps, block, "valid")
        loud = blocks[blocks > 10 ** ((_SILENCE + 0.691) / 10)]
        if not loud.size:
            return Loudness(None, peak)
        loud = loud[loud > loud.mean() * _RELATIVE_GATE]
        return Loudness(10 * math.log10(float(loud.mean())) - 0.691, peak)

    def _measure(self, piece: Any) -> None:
        channels, samples = piece.shape
        # a cut in the middle of a wave is no peak of it, so the first bit is left out
        beside = _BESIDE if self._past is None else -_BESIDE
        if self._past is None:
            self._past = np.zeros((channels, self._whole - self._size))
        sound = np.concatenate([self._past, piece], axis=1)
        self._peak = max(self._peak, float(np.abs(piece).max()))
        self._peak = self._peak_from(sound, self._past.shape[1] + beside)
        there = np.fft.rfft(sound, self._whole) * self._response
        weighted = np.fft.irfft(there, self._whole)[:, : sound.shape[1]]
        weighted = weighted[:, sound.shape[1] - samples :]
        self._past = sound[:, samples:]
        whole = samples // self._step
        steps = weighted[:, : whole * self._step].reshape(channels, whole, self._step)
        power = np.square(steps).mean(axis=2)
        weights = np.array(self._weights or [1.0] * channels)
        self._steps.extend(weights @ power)

    def _peak_from(self, sound: Any, begins: int) -> float:
        """The highest point of the wave between the samples too, from ``begins`` on
        and up to a little before its last one."""
        found, inner = self._peak, _PEAK_PIECE - 2 * _BESIDE
        for at in range(begins, sound.shape[1] - _BESIDE, inner):
            piece = sound[:, at - _BESIDE : at + inner + _BESIDE]
            size = piece.shape[1]
            # what is quieter than half of the peak does not reach it between samples
            if size <= 2 * _BESIDE or float(np.abs(piece).max()) < found / 2:
                continue
            finer = np.fft.irfft(np.fft.rfft(piece), _FINER * size) * _FINER
            edge = _FINER * _BESIDE
            found = max(found, float(np.abs(finer[:, edge:-edge]).max()))
        return found


def measured(
    pieces: Iterable[tuple[int, Any]], weights: Sequence[float] = ()
) -> Loudness | None:
    """The loudness of ``pieces``, each with its rate; None when there is none."""
    meter = None
    for rate, piece in pieces:
        meter = meter or Meter(rate, weights)
        meter.feed(piece)
    return meter.read() if meter is not None else None


def _weighting(rate: int, size: int) -> Any:
    """What the filters do to each frequency of ``size`` samples at ``rate``."""
    frequencies = np.minimum(np.fft.rfftfreq(size, 1 / rate), _WEIGHTED_AT / 2)
    delay = np.exp(-2j * np.pi * frequencies / _WEIGHTED_AT)
    above, below = (
        np.prod([one[0] + one[1] * delay + one[2] * delay**2 for one in ends], axis=0)
        for ends in _K_WEIGHTING
    )
    return above / below


__all__ = ["Meter", "measured"]
