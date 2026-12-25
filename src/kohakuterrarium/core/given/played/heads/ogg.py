"""Ogg: voice messages and other sounds in pages."""

from typing import BinaryIO

from kohakuterrarium.core.given.played.heads.facts import (
    Track,
    exactly,
    numbers,
    recording,
)
from kohakuterrarium.core.given.played.recording import Recording

_PAGE, _HEAD = b"OggS", 27
_BEGINS = 2
_END_BYTES = 128 * 1024
_OPUS_RATE = 48_000


def ogg(file: BinaryIO, size: int) -> Recording:
    tracks: list[Track] = []
    serial, skipped, at = b"", 0, 0
    while True:
        file.seek(at)
        head = exactly(file, _HEAD)
        if head[:4] != _PAGE or not head[5] & _BEGINS:
            break
        lengths = exactly(file, head[26])
        packet = exactly(file, sum(lengths))
        at = file.tell()
        if (track := _track(packet)) is None:
            continue
        if not track.moving and not serial:
            serial = head[14:18]
            if track.codec == "opus":
                [skipped] = numbers("<H", packet, 10)
        tracks.append(track)
    if not tracks:
        raise ValueError("neither sound nor picture")
    sound = next((one for one in tracks if not one.moving), None)
    seconds = 0.0
    if sound is not None and sound.rate:
        seconds = (_samples(file, size, serial) - skipped) / sound.rate
    return recording("ogg", size, seconds, tracks)


def _track(packet: bytes) -> Track | None:
    if packet[:8] == b"OpusHead":
        return Track("opus", packet[9], _OPUS_RATE)
    if packet[:7] == b"\x01vorbis":
        return Track("vorbis", packet[11], numbers("<I", packet, 12)[0])
    if packet[:5] == b"\x7fFLAC":
        [told] = numbers(">Q", packet, 27)
        return Track("flac", (told >> 41 & 7) + 1, told >> 44)
    if packet[:8] == b"Speex   ":
        rate, _, _, channels = numbers("<IIII", packet, 36)
        return Track("speex", channels, rate)
    if packet[:7] == b"\x80theora":
        wide, high = numbers(">HH", packet, 10)
        return Track("theora", width=wide * 16, height=high * 16, moving=True)
    return None


def _samples(file: BinaryIO, size: int, serial: bytes) -> int:
    """The last count of samples among the pages of one track."""
    file.seek(max(0, size - _END_BYTES))
    data = file.read()
    at = data.rfind(_PAGE)
    while at >= 0:
        if data[at + 14 : at + 18] == serial:
            [count] = numbers("<q", data, at + 6)
            if count >= 0:
                return count
        at = data.rfind(_PAGE, 0, at)
    return 0


__all__ = ["ogg"]
