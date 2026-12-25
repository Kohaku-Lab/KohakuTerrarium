"""A sound without a converter: made small enough, and drawn."""

import io
import wave

import numpy as np
import pytest
from PIL import Image

from kohakuterrarium.core.given.played.pcm.spectrogram import spectrogram
from kohakuterrarium.core.given.played.pcm.wav import PlainWav
from kohakuterrarium.core.given.played.recording import NeedsConverter, NotPlayable

RATE = 48_000


def _tone(pitch: float, seconds: float, level: float = 0.25):
    return level * np.sin(2 * np.pi * pitch * np.arange(round(seconds * RATE)) / RATE)


def _written(path, *channels):
    samples = np.round(np.stack(channels, axis=1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as file:
        file.setnchannels(len(channels))
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(samples.tobytes())
    return path


def _strengths(wav: bytes, *pitches: float) -> tuple[list[float], float]:
    """How strong each tone is in it, and its length."""
    with wave.open(io.BytesIO(wav)) as file:
        rate, channels = file.getframerate(), file.getnchannels()
        raw = np.frombuffer(file.readframes(file.getnframes()), "<i2")
    sound = raw.reshape(-1, channels)[:, 0] / 32767
    there = np.abs(np.fft.rfft(sound * np.hanning(len(sound)))) * 4 / len(sound)
    bins = [round(pitch * len(sound) / rate) for pitch in pitches]
    found = [float(there[b - 3 : b + 4].max()) if b < len(there) else 0 for b in bins]
    return found, len(sound) / rate


@pytest.mark.parametrize("room", [400_000, 200_000, 100_000, 60_000])
def test_a_wav_is_made_as_small_as_it_must_be(tmp_path, room):
    """Higher tones than the fewer samples can hold go, and do not come back lower."""
    both = _tone(400, 2) + _tone(15_000, 2)
    path = _written(tmp_path / "a.wav", both, both)
    wav = PlainWav().smaller(path, 0.5, 1, room)
    assert len(wav) <= room + 100
    rate = wave.open(io.BytesIO(wav)).getframerate()
    (low, high, folded), seconds = _strengths(wav, 400, 15_000, abs(rate - 15_000))
    assert seconds == pytest.approx(1, abs=0.001)
    assert low == pytest.approx(0.25, abs=0.01)
    assert high == pytest.approx(0.25 if rate == RATE else 0, abs=0.01)
    assert rate == RATE or folded < 0.01


def test_what_does_not_become_small_enough_needs_a_converter(tmp_path):
    path = _written(tmp_path / "a.wav", _tone(400, 2))
    with pytest.raises(NeedsConverter):
        PlainWav().smaller(path, 0, 2, 20_000)
    with pytest.raises(NotPlayable):
        PlainWav().smaller(path, 5, 2, 20_000)


def _bright(sound, seconds: float) -> tuple[float, float, float]:
    """Where the picture is brightest: its row, and its first and last column."""
    pieces = [(RATE, sound[None, at : at + 5000]) for at in range(0, len(sound), 5000)]
    jpeg, _ = spectrogram(pieces, 0, seconds)
    colours = np.asarray(Image.open(io.BytesIO(jpeg)).convert("RGB")).astype(float)
    # the strip with the level is above, and words beside it are grey
    colours[: len(colours) // 5] = 0
    is_tone = colours[..., 0] - colours[..., 2] > 40
    strength = colours.mean(axis=2) * is_tone
    rows, columns = np.nonzero(strength > strength.max() - 20)
    return rows.mean(), columns.min(), columns.max()


def test_a_tone_is_drawn_at_its_height_and_its_time():
    heights = [_bright(_tone(pitch, 2), 2)[0] for pitch in (100, 1000, 10_000)]
    first, second = heights[0] - heights[1], heights[1] - heights[2]
    assert first > 50 and first == pytest.approx(second, abs=3)

    silence = np.zeros(2 * RATE)
    _, begins, ends = _bright(np.concatenate([_tone(440, 2), silence]), 4)
    _, later, last = _bright(np.concatenate([silence, _tone(440, 2)]), 4)
    assert ends == pytest.approx(later, abs=12) and later - begins > 300
    assert last - later == pytest.approx(ends - begins, abs=12)
