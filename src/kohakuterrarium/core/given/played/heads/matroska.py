"""WebM and Matroska: elements in elements."""

from collections.abc import Iterator
from typing import BinaryIO

from kohakuterrarium.core.given.played.heads.facts import (
    Track,
    exactly,
    numbers,
    recording,
)
from kohakuterrarium.core.given.played.recording import Recording

_DOCUMENT, _DOCUMENT_TYPE = 0x1A45DFA3, 0x4282
_SEGMENT, _INFO, _TRACKS, _CLUSTER = 0x18538067, 0x1549A966, 0x1654AE6B, 0x1F43B675
_SCALE, _LENGTH = 0x2AD7B1, 0x4489
_ENTRY, _KIND, _CODEC = 0xAE, 0x83, 0x86
_VIDEO, _WIDTH, _HEIGHT = 0xE0, 0xB0, 0xBA
_AUDIO, _RATE, _CHANNELS = 0xE1, 0xB5, 0x9F
_MOST_BYTES = 4 * 1024 * 1024
_CODECS = {
    "V_MPEG4/ISO/AVC": "h264",
    "V_MPEGH/ISO/HEVC": "hevc",
    "A_PCM/INT/LIT": "pcm_s16le",
    "A_MPEG/L3": "mp3",
}

Elements = dict[int, bytes]


def matroska(file: BinaryIO, size: int) -> Recording:
    kind = "matroska"
    seconds, tracks = 0.0, []
    for name, length in _elements(file, size):
        if name == _DOCUMENT:
            told = _inside(exactly(file, min(length, _MOST_BYTES)))
            kind = told[_DOCUMENT_TYPE].decode("latin-1")
        elif name == _INFO:
            told = _inside(exactly(file, min(length, _MOST_BYTES)))
            scale = _whole(told.get(_SCALE) or b"\x0f\x42\x40")
            seconds = _broken(told.get(_LENGTH)) * scale / 1e9
        elif name == _TRACKS:
            data = exactly(file, min(length, _MOST_BYTES))
            entries = [_inside(one) for key, one in _parts(data) if key == _ENTRY]
            tracks = [one for one in map(_track, entries) if one is not None]
        elif name == _CLUSTER:
            break
    if not tracks:
        raise ValueError("neither sound nor picture")
    return recording(kind.strip("\0"), size, seconds, tracks)


def _number(data: bytes, at: int, marked: bool) -> tuple[int, int]:
    """A number that says its own length, and where it ends; ``marked`` as it stands."""
    if at >= len(data) or not data[at]:
        raise ValueError("a number is missing")
    length = 9 - data[at].bit_length()
    if at + length > len(data):
        raise ValueError("a number is cut off")
    value = int.from_bytes(data[at : at + length], "big")
    return value if marked else value & (1 << 7 * length) - 1, at + length


def _elements(file: BinaryIO, size: int) -> Iterator[tuple[int, int]]:
    """The elements of the file and of its segment, with ``file`` at their content."""
    at = 0
    while at < size:
        file.seek(at)
        head = file.read(12)
        name, behind = _number(head, 0, True)
        length, begins = _number(head, behind, False)
        # A live recording does not say how long a part is.
        if length == (1 << 7 * (begins - behind)) - 1:
            length = size - at - begins
        file.seek(at + begins)
        if name != _SEGMENT:
            yield name, length
            at += length
        at += begins


def _parts(data: bytes) -> Iterator[tuple[int, bytes]]:
    at = 0
    while at < len(data):
        name, at = _number(data, at, True)
        length, at = _number(data, at, False)
        yield name, data[at : at + length]
        at += length


def _inside(data: bytes) -> Elements:
    return dict(_parts(data))


def _whole(data: bytes | None) -> int:
    return int.from_bytes(data or b"", "big")


def _broken(data: bytes | None) -> float:
    if not data:
        return 0.0
    return float(numbers(">f" if len(data) == 4 else ">d", data)[0])


def _track(entry: Elements) -> Track | None:
    told = entry.get(_CODEC, b"").decode("latin-1").strip("\0")
    codec = _CODECS.get(told) or told.partition("_")[2].partition("/")[0].lower()
    match _whole(entry.get(_KIND)):
        case 1:
            shown = _inside(entry.get(_VIDEO, b""))
            width, height = _whole(shown.get(_WIDTH)), _whole(shown.get(_HEIGHT))
            return Track(codec, width=width, height=height, moving=True)
        case 2:
            heard = _inside(entry.get(_AUDIO, b""))
            channels = _whole(heard.get(_CHANNELS)) or 1
            return Track(codec, channels, round(_broken(heard.get(_RATE)) or 8000))
    return None


__all__ = ["matroska"]
