"""What a sound or a video is: the facts KT works with, and what goes wrong with one."""

from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.utils.media_types import media_type

# Of one sound at most so much goes to a model at once.
SOUND_BYTES = 8_000_000
# Of one recording at most so long is played at once; the rest with ``read`` and an offset.
SOUND_SECONDS = 20 * 60
VIDEO_SECONDS = 3 * 60


class NotPlayable(ValueError):
    """The file holds nothing KT can play."""


class NeedsConverter(NotPlayable):
    """It can be played with a converter, and this machine has none."""


@dataclass(frozen=True)
class Recording:
    """A sound or a video.

    ``container`` and ``codecs`` are FFmpeg's names. ``seconds`` is 0 where the file does
    not say it, ``channels`` without sound, ``width`` without a picture. Without ``codecs``
    only the container is known, and ``moving`` says that it is one of videos.
    """

    seconds: float
    size: int
    container: str
    codecs: tuple[str, ...] = ()
    channels: int = 0
    rate: int = 0
    width: int = 0
    height: int = 0
    moving: bool = False

    @property
    def is_video(self) -> bool:
        return self.moving or self.width > 0


@dataclass(frozen=True)
class Loudness:
    """How loud a sound is; None for what is silent or too short to tell."""

    lufs: float | None
    peak: float | None


def may_be_played(path: Path) -> bool:
    """Whether ``path`` is a sound or a video by its name."""
    return media_type(path).startswith(("audio/", "video/")) and path.is_file()


__all__ = [
    "SOUND_BYTES",
    "SOUND_SECONDS",
    "VIDEO_SECONDS",
    "Loudness",
    "NeedsConverter",
    "NotPlayable",
    "Recording",
    "may_be_played",
]
