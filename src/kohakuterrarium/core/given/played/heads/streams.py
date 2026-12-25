"""MP3, AAC and FLAC: sounds without a container."""

from typing import BinaryIO

from kohakuterrarium.core.given.played.heads.facts import (
    Track,
    exactly,
    numbers,
    recording,
)
from kohakuterrarium.core.given.played.recording import Recording

# How far behind the tags the first frame may begin.
_LOOK_BYTES = 128 * 1024
_V1 = (32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
_V2 = (8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)
_MP3_RATES = (44_100, 48_000, 32_000)
_AAC_RATES = (96_000, 88_200, 64_000, 48_000, 44_100, 32_000, 24_000, 22_050)
_AAC_RATES += (16_000, 12_000, 11_025, 8_000, 7_350)
_AAC_SAMPLES = 1024


def _behind_tag(file: BinaryIO) -> int:
    """Where the content begins behind an ID3 tag."""
    file.seek(0)
    head = file.read(10)
    if head[:3] != b"ID3" or len(head) < 10:
        return 0
    length = 0
    for byte in head[6:10]:
        length = length << 7 | byte & 0x7F
    return 10 + length + (10 if head[5] & 0x10 else 0)


class _Frame:
    """The head of one MP3 frame."""

    def __init__(self, head: int) -> None:
        version, layer = head >> 19 & 3, head >> 17 & 3
        bits, rate = head >> 12 & 15, head >> 10 & 3
        if head >> 21 != 0x7FF or version == 1 or layer != 1 or rate == 3:
            raise ValueError("no MP3")
        if bits in (0, 15):
            raise ValueError("no MP3")
        self.first = version == 3
        self.bit_rate = (_V1 if self.first else _V2)[bits - 1] * 1000
        self.rate = _MP3_RATES[rate] // {3: 1, 2: 2, 0: 4}[version]
        self.channels = 1 if head >> 6 & 3 == 3 else 2
        self.samples = 1152 if self.first else 576
        padding = head >> 9 & 1
        self.length = self.samples // 8 * self.bit_rate // self.rate + padding

    @property
    def beside(self) -> int:
        """Where a count of all frames stands behind the head."""
        if self.first:
            return 36 if self.channels == 2 else 21
        return 21 if self.channels == 2 else 13


def _first_frame(data: bytes) -> tuple[int, _Frame]:
    """The first frame that another one follows, or that is the last."""
    at = data.find(b"\xff")
    while 0 <= at <= len(data) - 4:
        try:
            frame = _Frame(numbers(">I", data, at)[0])
            follows = at + frame.length
            if follows + 4 <= len(data):
                _Frame(numbers(">I", data, follows)[0])
            return at, frame
        except ValueError:
            at = data.find(b"\xff", at + 1)
    raise ValueError("no MP3")


def mp3(file: BinaryIO, size: int) -> Recording:
    begins = _behind_tag(file)
    file.seek(begins)
    data = file.read(_LOOK_BYTES)
    at, frame = _first_frame(data)
    counted = _counted(data[at : at + 200], frame)
    if counted:
        seconds = counted * frame.samples / frame.rate
    else:
        seconds = (size - begins - at) * 8 / frame.bit_rate
    track = Track("mp3", frame.channels, frame.rate)
    return recording("mp3", size, seconds, [track])


def _counted(data: bytes, frame: _Frame) -> int:
    """How many frames the file says it has; 0 when it does not."""
    place = data[frame.beside :]
    if place[:4] in (b"Xing", b"Info") and len(place) >= 12 and place[7] & 1:
        return numbers(">I", place, 8)[0]
    if data[36:40] == b"VBRI" and len(data) >= 54:
        return numbers(">I", data, 50)[0]
    return 0


def aac(file: BinaryIO, size: int) -> Recording:
    at, frames = 0, 0
    track = None
    while at + 7 <= size:
        file.seek(at)
        head = exactly(file, 7)
        length = (head[3] & 3) << 11 | head[4] << 3 | head[5] >> 5
        if head[0] != 0xFF or head[1] & 0xF6 != 0xF0 or length < 7:
            break
        if track is None:
            rate = head[2] >> 2 & 15
            if rate >= len(_AAC_RATES):
                raise ValueError("no AAC")
            channels = (head[2] & 1) << 2 | head[3] >> 6
            track = Track("aac", channels, _AAC_RATES[rate])
        at, frames = at + length, frames + 1
    if track is None or frames < 2:
        raise ValueError("no AAC")
    return recording("aac", size, frames * _AAC_SAMPLES / track.rate, [track])


def flac(file: BinaryIO, size: int) -> Recording:
    file.seek(8)
    [told] = numbers(">Q", exactly(file, 18), 10)
    rate, channels = told >> 44, (told >> 41 & 7) + 1
    samples = told & (1 << 36) - 1
    return recording("flac", size, samples / rate, [Track("flac", channels, rate)])


__all__ = ["aac", "flac", "mp3"]
