"""A sound as a picture: which tones are in it, how strong and when (blocking)."""

import io
import math
from collections.abc import Iterable
from typing import Any

from kohakuterrarium.llm.media.played import clock
from kohakuterrarium.utils.deferred import deferred_module

np = deferred_module("numpy")
Image = deferred_module("PIL.Image")
ImageDraw = deferred_module("PIL.ImageDraw")
ImageFont = deferred_module("PIL.ImageFont")

WIDTH, HEIGHT = 960, 480
_LEFT, _TOP, _RIGHT, _BOTTOM = 46, 24, 18, 22
_LEVEL = 56
# Samples looked at together: long enough to part low notes, short enough for a beat.
_WINDOW_S = 0.085
_LOWEST, _HIGHEST = 30.0, 20_000.0
_WEAKEST = -100.0
_MARKS = (50, 100, 200, 500, 1000, 2000, 5000, 10_000)
_STEPS = (0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600)
_MOST_MARKS = 10
_BACK, _LINE, _WORDS, _WAVE = (
    (20, 18, 17),
    (92, 86, 80),
    (214, 208, 200),
    (232, 164, 74),
)
# From what is not there to what is strongest.
_COLOURS = (
    *((20, 18, 17), (52, 28, 74), (122, 38, 96)),
    *((196, 62, 66), (240, 142, 44), (252, 240, 170)),
)
_QUALITY = 88
ABOUT = (
    "low tones below, high ones above; brighter is stronger, from {weakest:.0f} dB to "
    "{strongest:.0f} dB; the strip on top is the level"
)


class Spectrogram:
    """Collects the pieces of a sound of ``seconds`` and draws them."""

    def __init__(self, rate: int, start: float, seconds: float) -> None:
        self._start, self._seconds = start, seconds
        self._size = 2 ** round(math.log2(rate * _WINDOW_S))
        self._columns = WIDTH - _LEFT - _RIGHT
        total = max(1.0, seconds * rate)
        # at least two looks for a column, and half of each look again in the next
        self._hop = int(min(self._size / 2, max(16.0, total / self._columns / 2)))
        self._window = np.hanning(self._size + 1)[:-1]
        self._full = (self._window.sum() / 2) ** 2
        self._total = total
        self._rows = HEIGHT - _TOP - _LEVEL - _BOTTOM
        self._highest = min(_HIGHEST, rate / 2)
        edges = np.geomspace(_LOWEST, self._highest, self._rows + 1)
        self._edges = edges * self._size / rate
        self._power = np.zeros((self._rows, self._columns))
        self._looks = np.zeros(self._columns)
        self._peaks = np.zeros(self._columns)
        self._waiting: Any = None
        # how many samples came, and where the first of those that wait is
        self._heard = self._at = 0

    def feed(self, sound: Any) -> None:
        """Take a piece, a row per channel."""
        self._note_level(sound)
        if self._waiting is None:
            # the first look is around the beginning
            self._waiting = np.zeros((sound.shape[0], self._size // 2))
        self._heard += sound.shape[1]
        sound = np.concatenate([self._waiting, sound], axis=1)
        self._waiting = self._look(sound)

    def _look(self, sound: Any) -> Any:
        """Take every whole look out of ``sound``; what is left waits."""
        count = (sound.shape[1] - self._size) // self._hop + 1
        if count <= 0:
            return sound
        looks = np.lib.stride_tricks.sliding_window_view(sound, self._size, axis=1)
        for first in range(0, count, 64):
            some = looks[:, first * self._hop : count * self._hop : self._hop][:, :64]
            power = np.square(np.abs(np.fft.rfft(some * self._window, axis=2)))
            rows = self._in_rows(power.mean(axis=0) / self._full)
            middle = self._at + (first + np.arange(rows.shape[1])) * self._hop
            columns = (middle / self._total * self._columns).astype(int)
            columns = columns.clip(0, self._columns - 1)
            np.add.at(self._power.T, columns, rows.T)
            np.add.at(self._looks, columns, 1)
        self._at += count * self._hop
        return sound[:, count * self._hop :]

    def _in_rows(self, power: Any) -> Any:
        """The strongest tone in the range of each row, a column per look."""
        bins = power.shape[1]
        low = np.floor(self._edges[:-1]).astype(int).clip(0, bins - 2)
        part = (self._edges[:-1] - low)[None]
        between = power[:, low] * (1 - part) + power[:, low + 1] * part
        first = np.ceil(self._edges[:-1]).astype(int).clip(0, bins - 1)
        last = np.maximum(np.ceil(self._edges[1:]).astype(int), first + 1)
        strongest = np.maximum.reduceat(power, first, axis=1)
        wide = last - first > 1
        return np.where(wide, np.maximum(strongest, between), between).T

    def _note_level(self, sound: Any) -> None:
        level = np.abs(sound).max(axis=0)
        at = self._heard + np.arange(level.size)
        columns = (at / self._total * self._columns).astype(int)
        np.maximum.at(self._peaks, columns.clip(0, self._columns - 1), level)

    def drawn(self) -> tuple[bytes, str]:
        """The picture as a JPEG, and what is to be seen on it."""
        if self._waiting is not None:
            after = np.zeros((self._waiting.shape[0], self._size // 2 + self._hop))
            self._look(np.concatenate([self._waiting, after], axis=1))
        strength = 10 * np.log10(self._filled() + 1e-20)
        strongest = 5 * math.ceil(max(float(strength.max()), _WEAKEST + 30) / 5)
        weakest = max(_WEAKEST, strongest - 80)
        share = ((strength - weakest) / (strongest - weakest)).clip(0, 1)
        steps = np.linspace(0, 1, len(_COLOURS))
        colours = [np.interp(share, steps, one) for one in zip(*_COLOURS)]
        rows = np.stack(colours, axis=2)[::-1].round().astype("uint8")
        picture = Image.new("RGB", (WIDTH, HEIGHT), _BACK)
        picture.paste(Image.fromarray(rows, "RGB"), (_LEFT, _TOP + _LEVEL))
        self._write(ImageDraw.Draw(picture))
        out = io.BytesIO()
        picture.save(out, "JPEG", quality=_QUALITY)
        return out.getvalue(), ABOUT.format(weakest=weakest, strongest=strongest)

    def _filled(self) -> Any:
        """The mean of each column; one without a look has that of the one before."""
        there = np.flatnonzero(self._looks)
        if not there.size:
            return self._power
        nearest = np.searchsorted(there, np.arange(self._columns), "right") - 1
        source = there[nearest.clip(0)]
        return self._power[:, source] / self._looks[source]

    def _write(self, draw: Any) -> None:
        font = ImageFont.load_default()
        top, foot = _TOP + _LEVEL, HEIGHT - _BOTTOM
        middle = _TOP + _LEVEL / 2
        for column, peak in enumerate(self._peaks.clip(0, 1)):
            high = peak * (_LEVEL / 2 - 3)
            x = _LEFT + column
            draw.line((x, middle - high, x, middle + high), fill=_WAVE)
        for tone in _MARKS:
            if tone < self._highest:
                share = math.log(tone / _LOWEST) / math.log(self._highest / _LOWEST)
                y = foot - share * self._rows
                draw.line((_LEFT - 4, y, _LEFT, y), fill=_LINE)
                name = f"{tone // 1000}k" if tone >= 1000 else str(tone)
                draw.text((_LEFT - 7, y), name, _WORDS, font, "rm")
        draw.text((4, _TOP - 12), "Hz", _WORDS, font, "lm")
        step = next(
            (s for s in _STEPS if self._seconds / s <= _MOST_MARKS),
            math.ceil(self._seconds / _MOST_MARKS),
        )
        number = math.ceil(self._start / step - 1e-9)
        while (at := number * step) <= self._start + self._seconds + 1e-9:
            x = _LEFT + (at - self._start) / self._seconds * (self._columns - 1)
            draw.line((x, foot, x, foot + 4), fill=_LINE)
            draw.text((x, foot + 13), clock(at), _WORDS, font, "mm")
            number += 1
        draw.line((_LEFT, top, _LEFT, foot), fill=_LINE)
        draw.line((_LEFT, foot, WIDTH - _RIGHT, foot), fill=_LINE)


def spectrogram(
    pieces: Iterable[tuple[int, Any]], start: float, seconds: float
) -> tuple[bytes, str] | None:
    """The picture of ``pieces``, each with its rate, and what is on it."""
    made = None
    for rate, piece in pieces:
        made = made or Spectrogram(rate, start, seconds)
        made.feed(piece)
    return made.drawn() if made is not None else None


__all__ = ["spectrogram"]
