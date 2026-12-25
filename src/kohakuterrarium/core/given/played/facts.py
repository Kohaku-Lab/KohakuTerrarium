"""What a recording is, by the converter of this machine or by the head of the file."""

from pathlib import Path

from kohakuterrarium.core.given.played.converter.here import CONVERTER
from kohakuterrarium.core.given.played.converter.protocol import Converter
from kohakuterrarium.core.given.played.heads.head import from_head
from kohakuterrarium.core.given.played.pcm.wav import PlainWav, is_plain
from kohakuterrarium.core.given.played.recording import NeedsConverter, Recording


def recording_of(path: Path) -> Recording:
    """What ``path`` is; :class:`NotPlayable` when it is no sound or video (blocking)."""
    found = CONVERTER.find()
    try:
        return found.about(path) if found is not None else from_head(path)
    except NeedsConverter:
        return from_head(path)


def sound_of(path: Path) -> Converter | PlainWav:
    """What gives the samples of ``path`` and measures it; a plain WAV needs no
    converter."""
    if CONVERTER.find() is None and is_plain(path):
        return PlainWav()
    return converter_for(path)


def converter_for(path: Path) -> Converter:
    """The converter to use for ``path``; :class:`NeedsConverter` without one."""
    if (found := CONVERTER.find()) is None:
        raise NeedsConverter(f"{path.name}: nothing here opens, cuts or converts it")
    return found


__all__ = ["converter_for", "recording_of", "sound_of"]
