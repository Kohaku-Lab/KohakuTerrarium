"""A file on this machine as a part of a message, and what the model will get of it."""

import base64
from pathlib import Path
from typing import Any

from kohakuterrarium.core.given.played.converter.here import CONVERTER, converts
from kohakuterrarium.core.given.played.recording import SOUND_BYTES
from kohakuterrarium.core.given.unseen import agent_senses
from kohakuterrarium.llm.media.preparation import shrink_image
from kohakuterrarium.llm.message import FilePart, ImagePart
from kohakuterrarium.llm.room import room_of
from kohakuterrarium.modules.tool.base import (
    DEFAULT_MAX_OUTPUT,
    MAX_DEFAULT_LINES,
    MAX_LINE_CHARS,
)
from kohakuterrarium.utils.file.guard import is_binary_file
from kohakuterrarium.utils.file.text.encoding import read_with
from kohakuterrarium.utils.media_types import media_type

# What every provider takes as a picture.
PICTURE_TYPES = ("image/png", "image/jpeg", "image/gif", "image/webp")
# Sounds that need nothing to open them.
PLAIN_SOUNDS = ("audio/mpeg", "audio/wav")
# What goes to a model without a converter: videos to one that watches, sounds to one that
# takes their format.
_PLAIN_VIDEOS = ("video/mp4", "video/quicktime", "video/webm")
_FORMATS = {"audio/mp4": "m4a", "audio/opus": "ogg"}
# A larger picture goes by its path, and is made smaller where it is read.
PICTURE_BYTES = 5 * 1024 * 1024
# A larger file is named with its place, not read into the message.
READ_BYTES = 10 * 1024 * 1024


def is_picture(path: Path) -> bool:
    """Whether ``path`` is given as a picture and not as a file."""
    return media_type(path) in PICTURE_TYPES


def _as_picture(raw: bytes, mime: str, name: str) -> ImagePart:
    data = base64.b64encode(raw).decode("ascii")
    return ImagePart(
        url=f"data:{mime};base64,{data}",
        detail="low",
        source_type="attachment",
        source_name=name,
    )


def by_path(path: Path) -> FilePart:
    """A file or a folder that is only told where it is."""
    return FilePart(path=str(path), name=path.name, mime=media_type(path))


def part_of(path: Path) -> ImagePart | FilePart:
    """A picture by its bytes, any other file or a folder by its path (blocking)."""
    if path.is_file() and is_picture(path) and path.stat().st_size <= PICTURE_BYTES:
        return _as_picture(path.read_bytes(), media_type(path), path.name)
    return by_path(path)


def smaller_picture(path: Path) -> ImagePart | None:
    """A picture that is too large as a smaller one; None when it is none (blocking)."""
    if not (path.is_file() and is_picture(path)):
        return None
    if path.stat().st_size <= PICTURE_BYTES:
        return None
    raw, mime = shrink_image(path.read_bytes(), PICTURE_BYTES)
    return _as_picture(raw, mime, path.name) if mime else None


def given_rules(agent: Any) -> dict[str, Any]:
    """What a client needs to say before sending what the model will get of a file.

    ``pictures``, ``sound`` and ``video``: whether it gets them; ``frames``: whether it
    gets pictures from a video. ``converts``: whether every kind of them can be opened;
    else ``formats`` are the sounds it gets as they are beside WAV and MP3, up to
    ``played_bytes``, and ``converter_mb`` what to download for the others, 0 where that is
    not possible. ``whole_text``: up to how many bytes it gets all of a text, of at most
    ``lines`` lines of ``line_chars`` characters. ``read_bytes``: from what size on it
    gets only the place of a file.
    """
    senses, llm = agent_senses(agent), getattr(agent, "llm", None)
    return {
        "pictures": senses.pictures,
        "sound": senses.sound,
        "video": senses.video,
        "frames": senses.pictures and not callable(getattr(agent, "supports", None)),
        "converts": converts(),
        "converter_mb": CONVERTER.fetchable_mb,
        "formats": sorted(senses.formats),
        "played_bytes": SOUND_BYTES,
        "whole_text": int(DEFAULT_MAX_OUTPUT.fitted(room_of(llm))),
        "lines": MAX_DEFAULT_LINES,
        "line_chars": MAX_LINE_CHARS,
        "read_bytes": READ_BYTES,
    }


def _is_whole(path: Path, rules: dict[str, Any]) -> bool:
    if path.stat().st_size > rules["whole_text"]:
        return False
    lines, _ = read_with(path, lambda file: file.read().splitlines())
    return len(lines) <= rules["lines"] and all(
        len(line) <= rules["line_chars"] for line in lines
    )


def _not_played(kind: str, size: int, rules: dict[str, Any]) -> str:
    if "converts" not in rules:
        return "content"
    is_sound = kind.startswith("audio/")
    if not rules["converts"]:
        wanted = rules.get("sound") if is_sound else rules.get("video")
        if not wanted and (is_sound or not rules.get("frames")):
            return "sound" if is_sound else "video"
        name = _FORMATS.get(kind) or kind.partition("/")[2]
        plain = kind in PLAIN_SOUNDS or name in rules.get("formats", ())
        plain = plain if is_sound else wanted and kind in _PLAIN_VIDEOS
        if plain and size <= rules.get("played_bytes", SOUND_BYTES):
            return ""
        return "converter" if rules.get("converter_mb") else "content"
    if is_sound:
        return "" if rules.get("sound") else "sound"
    if rules.get("video"):
        return ""
    return "frames" if rules.get("frames") else "video"


def not_given(path: Path, rules: dict[str, Any]) -> str:
    """What of a file the model does not get; empty when it gets all (blocking).

    ``picture``, ``sound`` (told how long and loud it is), ``frames`` (pictures from a
    video), ``video``, ``converter`` (all of it once there is one), ``pages``, ``rest``
    (only the beginning is shown) or ``content`` (only its place is told). The web page has
    the same in ``whatIsGiven``.
    """
    kind = media_type(path)
    if path.is_dir():
        return "content"
    if is_picture(path):
        return "" if rules.get("pictures", True) else "picture"
    if kind.startswith(("video/", "audio/")):
        return _not_played(kind, path.stat().st_size, rules)
    if path.stat().st_size > rules.get("read_bytes", READ_BYTES):
        return "content"
    if kind == "application/pdf":
        return "pages"
    if is_binary_file(path):
        return "content"
    return "" if "lines" not in rules or _is_whole(path, rules) else "rest"


__all__ = [
    "PICTURE_BYTES",
    "PICTURE_TYPES",
    "READ_BYTES",
    "by_path",
    "given_rules",
    "is_picture",
    "not_given",
    "part_of",
    "smaller_picture",
]
