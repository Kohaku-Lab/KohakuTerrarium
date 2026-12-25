"""What KT asks of a converter; each call blocks."""

from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from kohakuterrarium.core.given.played.recording import Loudness, Recording

if TYPE_CHECKING:
    from PIL import Image

# Kinds of files that are opened. Playlists are not among them: they name other files.
FORMATS = (
    "3g2,3gp,aac,ac3,aiff,amr,ape,asf,au,avi,caf,flac,flv,m4a,matroska,mov,mp3,mp4,"
    "mpeg,mpegts,ogg,tta,w64,wav,webm,wv"
)
# A small copy of a video: its longer side, pictures a second, and the bits of its sound.
COPY_SIDE, COPY_RATE, COPY_SOUND_BITS = 640, 10, 48_000
COPY_QUALITY, COPY_PRESET = "28", "veryfast"


class Converter(Protocol):
    """Reads recordings; :class:`NotPlayable` tells what goes wrong with one."""

    def about(self, path: Path) -> Recording:
        """What the file is."""

    def samples(
        self, path: Path, start: float, seconds: float
    ) -> Iterator[tuple[int, Any]]:
        """The sound of a part in pieces: the samples a second, and an array of numbers
        from -1 to 1 with a row per channel."""

    def loudness(self, path: Path, start: float, seconds: float) -> Loudness | None:
        """How loud a part of it is, by EBU R 128."""

    def mp3(
        self, path: Path, start: float, seconds: float, bits: int, rate: int, wide: bool
    ) -> bytes:
        """The sound of a part as MP3 with ``bits`` a second; ``wide`` is stereo."""

    def pictures(
        self, path: Path, times: list[float], side: int
    ) -> "list[tuple[float, Image.Image]]":
        """The pictures at ``times``, no larger than ``side`` and upright."""

    def mp4(self, path: Path, start: float, seconds: float, bits: int) -> bytes:
        """A small copy of a part, its picture with at most ``bits`` a second."""


__all__ = [
    "COPY_PRESET",
    "COPY_QUALITY",
    "COPY_RATE",
    "COPY_SIDE",
    "COPY_SOUND_BITS",
    "Converter",
    "FORMATS",
]
