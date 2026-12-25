"""The sound of a recording: measured, and made so that services take it (blocking)."""

from collections.abc import Collection
from pathlib import Path

from kohakuterrarium.core.given.played.converter.here import converts
from kohakuterrarium.core.given.played.facts import converter_for, sound_of
from kohakuterrarium.core.given.played.heads.mp4 import CONTAINER as MP4
from kohakuterrarium.core.given.played.pcm.spectrogram import spectrogram
from kohakuterrarium.core.given.played.pcm.wav import PlainWav
from kohakuterrarium.core.given.played.recording import (
    Loudness,
    NotPlayable,
    Recording,
)

# Of one sound at most so much is played at once; the rest with ``read`` and an offset.
SOUND_SECONDS = 20 * 60
SOUND_BYTES = 8_000_000
# A longer WAV goes as MP3, a tenth of its size.
_WAV_BYTES = 2_000_000
_BIT_RATES = (128_000, 96_000, 64_000, 48_000, 32_000)
_STEREO_FROM, _FULL_FROM = 96_000, 64_000
# What services call the sounds that only some of them take.
_NAMES = {"ogg": "ogg", "flac": "flac", "aac": "aac", "aiff": "aiff", MP4: "m4a"}


def loudness_of(path: Path, start: float, seconds: float) -> Loudness | None:
    """How loud a part of it is; None where that cannot be measured."""
    try:
        return sound_of(path).loudness(path, start, seconds)
    except (NotPlayable, ValueError):
        return None


def picture_of(path: Path, start: float, seconds: float) -> tuple[bytes, str]:
    """A part of it as a spectrogram, a JPEG, and what is to be seen on that."""
    made = spectrogram(sound_of(path).samples(path, start, seconds), start, seconds)
    if made is None:
        raise NotPlayable(f"{path.name}: no sound in this part")
    return made


def playable_sound(
    path: Path,
    about: Recording,
    start: float,
    seconds: float,
    formats: Collection[str] = (),
) -> tuple[bytes, str]:
    """A part of its sound and the name of its format.

    A small whole one stays as it is: ``mp3``, ``wav``, and without a converter also one
    of ``formats``. A plain ``wav`` is cut and made smaller without one too. Everything
    else becomes ``mp3``.
    """
    if (start, seconds) == (0, about.seconds):
        if kind := _as_it_is(about, formats):
            return path.read_bytes(), kind
    if isinstance(sound := sound_of(path), PlainWav):
        return sound.smaller(path, start, seconds, SOUND_BYTES), "wav"
    fits = SOUND_BYTES * 8 / max(seconds, 1)
    bits = next((rate for rate in _BIT_RATES if rate <= fits), _BIT_RATES[-1])
    rate = 44_100 if bits >= _FULL_FROM else 24_000
    wide = about.channels > 1 and bits >= _STEREO_FROM
    return converter_for(path).mp3(path, start, seconds, bits, rate, wide), "mp3"


def _as_it_is(about: Recording, formats: Collection[str]) -> str:
    if about.container == "mp3" and about.size <= SOUND_BYTES:
        return "mp3"
    limit = _WAV_BYTES if converts() else SOUND_BYTES
    if about.container == "wav":
        plain = about.codecs == ("pcm_s16le",) and about.channels <= 2
        return "wav" if plain and about.size <= limit else ""
    name = "" if converts() or about.is_video else _NAMES.get(about.container, "")
    return name if name in formats and about.size <= SOUND_BYTES else ""


__all__ = [
    "SOUND_BYTES",
    "SOUND_SECONDS",
    "loudness_of",
    "picture_of",
    "playable_sound",
]
