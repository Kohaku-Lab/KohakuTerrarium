"""A file on this machine as a part of a message, and what the model will get of it."""

import base64
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from kohakuterrarium.core.given.fitting import Fits, fits, fitting_rules
from kohakuterrarium.core.given.played.recording import SOUND_BYTES, NotPlayable
from kohakuterrarium.core.given.unseen import agent_senses
from kohakuterrarium.llm.media.preparation import shrink_image
from kohakuterrarium.llm.message import FilePart, ImagePart
from kohakuterrarium.llm.room import room_of
from kohakuterrarium.modules.tool.base import (
    DEFAULT_MAX_OUTPUT,
    MAX_DEFAULT_LINES,
    MAX_LINE_CHARS,
)
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.file.atomic import read_all
from kohakuterrarium.utils.file.guard import is_binary_file
from kohakuterrarium.utils.file.text.encoding import read_with
from kohakuterrarium.utils.media_types import media_type

converter = deferred_module("kohakuterrarium.core.given.played.converter.here")
recording_of = deferred("kohakuterrarium.core.given.played.facts:recording_of")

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
# A recording that is longer by less than this is played as a whole.
_SPARE_SECONDS = 0.5
# Of a PDF with more pages the creature picks some itself.
_PAGES = 20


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
        return _as_picture(read_all(path), media_type(path), path.name)
    return by_path(path)


def smaller_picture(path: Path) -> ImagePart | None:
    """A picture that is too large as a smaller one; None when it is none (blocking)."""
    if not (path.is_file() and is_picture(path)):
        return None
    if path.stat().st_size <= PICTURE_BYTES:
        return None
    raw, mime = shrink_image(read_all(path), PICTURE_BYTES)
    return _as_picture(raw, mime, path.name) if mime else None


def given_rules(agent: Any) -> dict[str, Any]:
    """What a client needs to say before sending what the model will get of a file.

    ``pictures``, ``sound`` and ``video``: whether it gets them; ``frames``: whether it
    gets pictures from a video. ``converts``: whether every kind of them can be opened;
    else ``formats`` are the sounds it gets as they are beside WAV and MP3, up to
    ``played_bytes``, and ``converter_mb`` what to download for the others, 0 where that is
    not possible. ``whole_text``: up to how many bytes it gets all of a text, of at most
    ``lines`` lines of ``line_chars`` characters. ``read_bytes``: from what size on it
    gets only the place of a file. ``fits``: see :func:`fitting_rules`. ``opens``: it is
    an agent with a program of its own that opens every file, and each picture it does not
    get, at its place.
    """
    senses, llm = agent_senses(agent), getattr(agent, "llm", None)
    room, is_other = room_of(llm), callable(getattr(agent, "supports", None))
    return {
        "pictures": senses.pictures,
        "sound": senses.sound,
        "video": senses.video,
        "opens": is_other,
        "frames": senses.pictures and not is_other,
        "converts": converter.converts(),
        "converter_mb": converter.CONVERTER.fetchable_mb,
        "formats": sorted(senses.formats),
        "played_bytes": SOUND_BYTES,
        "whole_text": int(DEFAULT_MAX_OUTPUT.fitted(room)),
        "lines": MAX_DEFAULT_LINES,
        "line_chars": MAX_LINE_CHARS,
        "read_bytes": READ_BYTES,
        "fits": fitting_rules(room),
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


def _cut(path: Path, kind: str, rules: dict[str, Any], fit: Fits) -> str:
    """``heard`` or ``watched`` when only the first part of a recording is played."""
    is_sound = kind.startswith("audio/")
    most = fit.heard if is_sound else fit.watched
    try:
        if most is None or recording_of(path).seconds <= most + _SPARE_SECONDS:
            return ""
    except NotPlayable:
        return ""
    if not rules["converts"] and kind != "audio/wav":
        return "converter" if rules.get("converter_mb") else "content"
    return "heard" if is_sound else "watched"


def not_given(path: Path, rules: dict[str, Any], fit: Fits | None = None) -> str:
    """What of a file the model does not get; empty when it gets all (blocking).

    ``picture``, ``sound`` (told how long and loud it is), ``frames`` (pictures from a
    video), ``video``, ``converter`` (all of it once there is one), ``heard`` and ``watched`` (only the first part is played), ``pages``,
    ``few`` (only so many pages at once), ``rest`` (only the beginning is shown) or
    ``content`` (only its place is told). ``opens`` stands for each of them but sounds and
    videos where the agent opens files by its own program. ``fit`` is what the message
    brings; without it ``path`` comes alone. The web page has the same in ``whatIsGiven``.
    """
    kind = media_type(path)
    alone = is_picture(path)
    fit = fit or fits(rules, not alone, alone)
    if rules.get("opens") and not kind.startswith(("video/", "audio/")):
        return "" if alone and rules.get("pictures", True) else "opens"
    if path.is_dir():
        return "content"
    if alone:
        return "" if rules.get("pictures", True) else "picture"
    if kind.startswith(("video/", "audio/")):
        missing = _not_played(kind, path.stat().st_size, rules)
        return missing or _cut(path, kind, rules, fit)
    if path.stat().st_size > rules.get("read_bytes", READ_BYTES):
        return "content"
    if kind == "application/pdf":
        return "few" if fit.pages is not None and fit.pages < _PAGES else "pages"
    if is_binary_file(path):
        return "content"
    return "" if "lines" not in rules or _is_whole(path, rules) else "rest"


def last_not_given(paths: Sequence[Path], rules: dict[str, Any]) -> tuple[str, Fits]:
    """:func:`not_given` of the last of the ``paths`` one message brings, or ``crowded``
    for a picture without a place, and what the message brings of each (blocking)."""
    last, pictures = paths[-1], sum(map(is_picture, paths))
    fit = fits(rules, len(paths) - pictures, pictures)
    missing = not_given(last, rules, fit)
    if not missing and is_picture(last) and pictures > (fit.pictures or pictures):
        missing = "crowded"
    return missing, fit


__all__ = [
    "PICTURE_BYTES",
    "PICTURE_TYPES",
    "READ_BYTES",
    "by_path",
    "given_rules",
    "is_picture",
    "last_not_given",
    "not_given",
    "part_of",
    "smaller_picture",
]
