"""MP4, M4A, MOV and 3GP: boxes in boxes."""

from collections.abc import Iterator
from typing import BinaryIO

from kohakuterrarium.core.given.played.heads.facts import (
    Track,
    exactly,
    numbers,
    recording,
)
from kohakuterrarium.core.given.played.recording import Recording

CONTAINER = "mov,mp4,m4a,3gp,3g2,mj2"
_MOST_BYTES = 32 * 1024 * 1024
_CODECS = {
    b"avc1": "h264",
    b"avc3": "h264",
    b"hvc1": "hevc",
    b"hev1": "hevc",
    b"vp08": "vp8",
    b"vp09": "vp9",
    b"av01": "av1",
    b"mp4v": "mpeg4",
    b"mp4a": "aac",
    b"Opus": "opus",
    b".mp3": "mp3",
    b"fLaC": "flac",
    b"samr": "amr_nb",
    b"sawb": "amr_wb",
}


def mp4(file: BinaryIO, size: int) -> Recording:
    index = _index(file, size)
    inside = dict(_boxes(index))
    seconds = _length(inside[b"mvhd"])
    tracks = [
        track
        for name, box in _boxes(index)
        if name == b"trak" and (track := _track(box)) is not None
    ]
    if not tracks:
        raise ValueError("neither sound nor picture")
    return recording(CONTAINER, size, seconds, tracks)


def _index(file: BinaryIO, size: int) -> bytes:
    """What the box ``moov`` holds, wherever it stands."""
    at = 0
    while at + 8 <= size:
        file.seek(at)
        length, name = numbers(">I4s", exactly(file, 8))
        head = 8
        if length == 1:
            [length], head = numbers(">Q", exactly(file, 8)), 16
        length = length or size - at
        if length < head:
            break
        if name == b"moov":
            if length > _MOST_BYTES:
                break
            return exactly(file, length - head)
        at += length
    raise ValueError("no index in it")


def _boxes(data: bytes) -> Iterator[tuple[bytes, bytes]]:
    at = 0
    while at + 8 <= len(data):
        length, name = numbers(">I4s", data, at)
        if length < 8:
            return
        yield name, data[at + 8 : at + length]
        at += length


def _inside(data: bytes, *names: bytes) -> bytes:
    """The box that is found by going into each of ``names``; empty without one."""
    for name in names:
        data = dict(_boxes(data)).get(name, b"")
    return data


def _length(box: bytes) -> float:
    if box[:1] == b"\1":
        scale, length = numbers(">IQ", box, 20)
        unknown = (1 << 64) - 1
    else:
        scale, length = numbers(">II", box, 12)
        unknown = (1 << 32) - 1
    return 0.0 if length == unknown else length / scale


def _track(box: bytes) -> Track | None:
    media = _inside(box, b"mdia")
    kind = _inside(media, b"hdlr")[8:12]
    entry = _inside(media, b"minf", b"stbl", b"stsd")[8:]
    if kind not in (b"vide", b"soun") or not entry:
        return None
    name = entry[4:8]
    codec = _CODECS.get(name) or name.decode("latin-1").strip().lower()
    if kind == b"vide":
        width, height = numbers(">HH", entry, 32)
        return Track(codec, width=width, height=height, moving=True)
    [channels], [rate] = numbers(">H", entry, 24), numbers(">I", entry, 32)
    return Track(codec, channels, rate >> 16)


__all__ = ["CONTAINER", "mp4"]
