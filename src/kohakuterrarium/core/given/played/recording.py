"""What a sound or a video file is, read from the file itself (blocking)."""

import wave
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.media_types import media_type

av = deferred_module("av")

# Playlists are not among them: they name other files and addresses.
_FORMATS = (
    "3g2,3gp,aac,ac3,aiff,amr,ape,asf,au,avi,caf,flac,flv,m4a,matroska,mov,mp3,mp4,"
    "mpeg,mpegts,ogg,tta,w64,wav,webm,wv"
)
_MILLION = 1_000_000


class NotPlayable(ValueError):
    """The file holds nothing KT can play."""


@dataclass(frozen=True)
class Recording:
    """A sound or a video; ``channels`` is 0 without sound, ``width`` without a picture."""

    seconds: float
    size: int
    container: str
    codecs: tuple[str, ...] = ()
    channels: int = 0
    rate: int = 0
    width: int = 0
    height: int = 0

    @property
    def is_video(self) -> bool:
        return self.width > 0


def converts() -> bool:
    """Whether this installation can open more than WAV and MP3."""
    return find_spec("av") is not None


def may_be_played(path: Path) -> bool:
    """Whether ``path`` is a sound or a video by its name."""
    return media_type(path).startswith(("audio/", "video/")) and path.is_file()


@contextmanager
def opened(path: Path) -> Iterator[Any]:
    """The file for reading; :class:`NotPlayable` for what goes wrong with it."""
    try:
        with av.open(str(path), options={"format_whitelist": _FORMATS}) as container:
            yield container
    except (av.FFmpegError, UnicodeError) as error:
        raise NotPlayable(f"{path.name}: {error}") from error


def sound_of(container: Any) -> Any:
    """Its first sound track, or None."""
    return next(iter(container.streams.audio), None)


def picture_of(container: Any) -> Any:
    """Its first moving picture, or None; the cover of a song is none."""
    covers = av.stream.Disposition.attached_pic
    tracks = (s for s in container.streams.video if not s.disposition & covers)
    return next((s for s in tracks if s.codec_context.width), None)


def recording_of(path: Path) -> Recording:
    """What ``path`` is; :class:`NotPlayable` when it is no sound or video."""
    if not converts():
        return _plainly(path)
    with opened(path) as container:
        sound, picture = sound_of(container), picture_of(container)
        if sound is None and picture is None:
            raise NotPlayable(f"{path.name}: neither sound nor picture")
        tracks = [track for track in (picture, sound) if track is not None]
        found = Recording(
            seconds=container.duration / _MILLION if container.duration else 0.0,
            size=path.stat().st_size,
            container=container.format.name,
            codecs=tuple(track.codec_context.name for track in tracks),
            channels=sound.codec_context.channels if sound else 0,
            rate=sound.codec_context.sample_rate if sound else 0,
            width=picture.codec_context.width if picture else 0,
            height=picture.codec_context.height if picture else 0,
        )
        if found.seconds > 0:
            return found
        # What a browser records says nothing of its length.
        return Recording(**{**vars(found), "seconds": _counted(container, tracks[0])})


def _counted(container: Any, track: Any) -> float:
    end = 0.0
    for packet in container.demux(track):
        if packet.pts is not None:
            end = max(
                end, float((packet.pts + (packet.duration or 0)) * track.time_base)
            )
    return end


def _plainly(path: Path) -> Recording:
    """The same for WAV and MP3 without the library that opens the others."""
    size, kind = path.stat().st_size, media_type(path)
    if kind == "audio/mpeg":
        with path.open("rb") as file:
            head = file.read(3)
        if head != b"ID3" and not (head[:1] == b"\xff" and head[1:2] >= b"\xe0"):
            raise NotPlayable(f"{path.name}: no MP3")
        return Recording(0.0, size, "mp3", ("mp3",), 2)
    try:
        with wave.open(str(path), "rb") as sound:
            rate, width = sound.getframerate(), sound.getsampwidth()
            return Recording(
                seconds=sound.getnframes() / rate,
                size=size,
                container="wav",
                codecs=("pcm_s16le" if width == 2 else f"pcm_{width}",),
                channels=sound.getnchannels(),
                rate=rate,
            )
    except (wave.Error, EOFError, ZeroDivisionError) as error:
        raise NotPlayable(f"{path.name}: {error}") from error


__all__ = [
    "NotPlayable",
    "Recording",
    "av",
    "converts",
    "may_be_played",
    "opened",
    "picture_of",
    "recording_of",
    "sound_of",
]
