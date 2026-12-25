"""WAV and AIFF: files of named chunks."""

from collections.abc import Iterator
from typing import BinaryIO

from kohakuterrarium.core.given.played.heads.facts import (
    Track,
    exactly,
    numbers,
    recording,
)
from kohakuterrarium.core.given.played.recording import Recording

_PCM, _FLOAT, _EXTENSIBLE = 1, 3, 0xFFFE
_OTHERS = {2: "adpcm_ms", 6: "pcm_alaw", 7: "pcm_mulaw", 0x11: "adpcm_ima_wav"}
_OTHERS |= {0x55: "mp3"}
_AIFF_PLAIN = {b"NONE": "be", b"twos": "be", b"sowt": "le"}


def _chunks(file: BinaryIO, order: str, size: int) -> Iterator[tuple[bytes, int]]:
    """The name and length of each chunk, with ``file`` at its content."""
    at = 12
    while at + 8 <= size:
        file.seek(at)
        name, length = numbers(f"{order}4sI", exactly(file, 8))
        yield name, min(length, size - at - 8)
        at += 8 + length + length % 2


def wav(file: BinaryIO, size: int) -> Recording:
    track, per_second = None, 0
    for name, length in _chunks(file, "<", size):
        if name == b"fmt ":
            told = exactly(file, min(length, 40))
            kind, channels, rate, per_second, _, bits = numbers("<HHIIHH", told)
            if kind == _EXTENSIBLE:
                [kind] = numbers("<H", told, 24)
            track = Track(_wav_codec(kind, bits), channels, rate)
        elif name == b"data" and track is not None:
            # What was written while it was recorded names no length.
            length = length or size - file.tell()
            return recording("wav", size, length / per_second, [track])
    raise ValueError("no sound in it")


def _wav_codec(kind: int, bits: int) -> str:
    if kind == _PCM:
        return "pcm_u8" if bits == 8 else f"pcm_s{bits}le"
    if kind == _FLOAT:
        return f"pcm_f{bits}le"
    return _OTHERS.get(kind, f"wav_{kind:04x}")


def aiff(file: BinaryIO, size: int) -> Recording:
    for name, length in _chunks(file, ">", size):
        if name != b"COMM":
            continue
        told = exactly(file, min(length, 22))
        channels, frames, bits, power, part = numbers(">HIHHQ", told)
        rate = round(part * 2.0 ** (power - 16383 - 63))
        packed = told[18:22] or b"NONE"
        codec = packed.decode("latin-1").lower()
        if order := _AIFF_PLAIN.get(packed):
            codec = f"pcm_s{bits}{order}"
        return recording("aiff", size, frames / rate, [Track(codec, channels, rate)])
    raise ValueError("no sound in it")


__all__ = ["aiff", "wav"]
