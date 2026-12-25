"""The facts a head gives, and reading numbers from a file."""

import struct
from dataclasses import dataclass, replace
from typing import BinaryIO

from kohakuterrarium.core.given.played.recording import Recording


@dataclass(frozen=True)
class Track:
    """One sound or one moving picture in a file."""

    codec: str
    channels: int = 0
    rate: int = 0
    width: int = 0
    height: int = 0
    moving: bool = False


def recording(
    container: str, size: int, seconds: float, tracks: list[Track]
) -> Recording:
    """The recording with the first picture and the first sound among ``tracks``."""
    picture = next((one for one in tracks if one.moving), None)
    sound = next((one for one in tracks if not one.moving), None)
    found = Recording(
        seconds=max(seconds, 0.0),
        size=size,
        container=container,
        codecs=tuple(one.codec for one in (picture, sound) if one is not None),
        moving=picture is not None,
    )
    if picture is not None:
        found = replace(found, width=picture.width, height=picture.height)
    if sound is not None:
        found = replace(found, channels=sound.channels, rate=sound.rate)
    return found


def exactly(file: BinaryIO, count: int) -> bytes:
    """The next ``count`` bytes; ValueError where the file ends before."""
    data = file.read(count)
    if len(data) != count:
        raise ValueError("the file ends too early")
    return data


def numbers(layout: str, data: bytes, at: int = 0) -> tuple[int, ...]:
    """``struct.unpack_from``, with ValueError for what is not there."""
    try:
        return struct.unpack_from(layout, data, at)
    except struct.error as error:
        raise ValueError(str(error)) from error


__all__ = ["Track", "exactly", "numbers", "recording"]
