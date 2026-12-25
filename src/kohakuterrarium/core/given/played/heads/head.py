"""Which kind of file it is, and what its head says."""

from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from kohakuterrarium.core.given.played.heads.chunks import aiff, wav
from kohakuterrarium.core.given.played.heads.matroska import matroska
from kohakuterrarium.core.given.played.heads.mp4 import CONTAINER, mp4
from kohakuterrarium.core.given.played.heads.ogg import ogg
from kohakuterrarium.core.given.played.heads.streams import aac, flac, mp3
from kohakuterrarium.core.given.played.recording import NotPlayable, Recording

Reader = Callable[[BinaryIO, int], Recording]

_BOXES = (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip")
_READERS: tuple[tuple[int, tuple[bytes, ...], str, Reader], ...] = (
    (8, (b"WAVE",), "wav", wav),
    (8, (b"AIFF", b"AIFC"), "aiff", aiff),
    (0, (b"OggS",), "ogg", ogg),
    (0, (b"fLaC",), "flac", flac),
    (0, (b"\x1a\x45\xdf\xa3",), "matroska", matroska),
    (4, _BOXES, CONTAINER, mp4),
    (0, (b"\xff\xf0", b"\xff\xf1", b"\xff\xf8", b"\xff\xf9"), "aac", aac),
    (0, (b"ID3", b"\xff"), "mp3", mp3),
)
# Kinds that only a converter opens, and whether they are videos.
_OTHERS: tuple[tuple[int, bytes, str, bool], ...] = (
    (8, b"AVI ", "avi", True),
    (0, b"FLV", "flv", True),
    (0, b"\x00\x00\x01\xba", "mpeg", True),
    (0, b"\x00\x00\x01\xb3", "mpeg", True),
    (0, b"\x30\x26\xb2\x75", "asf", False),
    (0, b"#!AMR", "amr", False),
    (0, b"caff", "caf", False),
    (0, b".snd", "au", False),
    (0, b"riff", "w64", False),
    (0, b"wvpk", "wv", False),
    (0, b"TTA1", "tta", False),
    (0, b"MAC ", "ape", False),
    (0, b"\x0b\x77", "ac3", False),
)
_STREAM_PACKET = 188
_UNREADABLE = (ValueError, KeyError, IndexError, ArithmeticError)


def from_head(path: Path) -> Recording:
    """What the file says of itself; :class:`NotPlayable` for what is no recording.

    Of a known kind whose head cannot be read, only the kind is told.
    """
    size = path.stat().st_size
    with path.open("rb") as file:
        begins = file.read(_STREAM_PACKET + 1)
        for at, marks, name, read in _READERS:
            if not begins[at:].startswith(marks):
                continue
            try:
                return read(file, size)
            except _UNREADABLE as error:
                # Their mark is too short to tell more than a guess.
                if name in ("mp3", "aac"):
                    raise NotPlayable(f"{path.name}: {error}") from error
                return Recording(0.0, size, name, moving=_shows(path))
    for at, mark, name, moving in _OTHERS:
        if begins[at:].startswith(mark):
            return Recording(0.0, size, name, moving=moving or _shows(path))
    if begins[:1] == b"G" and begins[_STREAM_PACKET:] == b"G":
        return Recording(0.0, size, "mpegts", moving=True)
    raise NotPlayable(f"{path.name}: neither sound nor picture")


def _shows(path: Path) -> bool:
    return path.suffix.lower() in (".mp4", ".mov", ".mkv", ".webm", ".wmv", ".3gp")


__all__ = ["from_head"]
