"""A sound or a video as parts of a message (blocking).

:func:`described` tells what it is; :func:`filled` adds what one model is played of it,
in the shape of :mod:`kohakuterrarium.llm.media.played`. The parts stay with the message,
so a model gets the same in every turn, and another one gets what it takes.
"""

import base64
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.core.given.played.converter.here import converts
from kohakuterrarium.core.given.played.facts import recording_of
from kohakuterrarium.core.given.played.recording import (
    SOUND_SECONDS,
    VIDEO_SECONDS,
    Loudness,
    NeedsConverter,
    NotPlayable,
    Recording,
)
from kohakuterrarium.core.given.played.sound import (
    loudness_of,
    picture_of,
    playable_sound,
)
from kohakuterrarium.core.given.played.video import (
    FRAMES,
    frames_of,
    small_video,
)
from kohakuterrarium.llm.media.played import (
    SOUND,
    SOUND_TOKENS,
    VIDEO,
    VIDEO_TOKENS,
    clock,
    is_taken,
    kind_of,
    sound_type,
)
from kohakuterrarium.llm.room import PICTURE_TOKENS
from kohakuterrarium.llm.senses import Senses
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

FRAME, SPECTROGRAM = "video_frame", "spectrogram"
_MEASURED_FROM_S = 0.4
_CHANNELS = {1: "mono", 2: "stereo"}

Part = dict[str, Any]


def described(path: Path, start: float = 0, seconds: float = 0) -> list[Part]:
    """What ``path`` is from ``start`` on for ``seconds``, or to its end.

    Raises :class:`NotPlayable` for what is no recording and for a part that is not
    in it.
    """
    about, asked = recording_of(path), [start, seconds]
    if about.seconds:
        if start >= about.seconds:
            raise NotPlayable(f"It is only {_length(about.seconds)} long.")
        left = about.seconds - start
        seconds = min(seconds, left) if seconds else left
    heard = min(seconds, SOUND_SECONDS)
    loud = loudness_of(path, start, heard) if about.channels else None
    said = _said(about)
    if loud is not None:
        said += f" {_loudness(loud, start, heard, about.seconds)}"
    stat = path.stat()
    made_from = [stat.st_size, stat.st_mtime_ns]
    sound = _part(SOUND, path, about, made_from, start, heard)
    sound["meta"]["looked_at"] = heard
    if not about.is_video:
        # its spectrogram, for a model that sees and does not hear
        is_silent = loud is not None and loud.peak is None
        sound["meta"] |= {"asked": asked, "frames": [] if is_silent else None}
        return [_text(said), sound]
    video = _part(VIDEO, path, about, made_from, start, min(seconds, VIDEO_SECONDS))
    video["meta"] |= {"looked_at": seconds, "frames": None, "times": []}
    video["meta"]["asked"] = asked
    if about.channels:
        video["meta"]["sound"] = sound
    return [_text(said), video]


def _part(
    kind: str,
    path: Path,
    about: Recording,
    made_from: list[int],
    start: float,
    seconds: float,
) -> Part:
    meta = {
        "source_name": path.name,
        "bytes": 0,
        "start": start,
        "seconds": seconds,
        "of": about.seconds,
        "made_from": made_from,
    }
    if kind == VIDEO:
        return {"type": "video_url", "video_url": {"url": ""}, "meta": meta}
    held = {"url": "", "format": "mp3"}
    return {"type": "input_audio", "input_audio": held, "meta": meta}


def lacks(parts: list[Part], senses: Senses, most: int | None = None) -> bool:
    """Whether :func:`filled` would change something of ``parts``."""
    if waits(parts) and converts() or _changes(parts, senses, most):
        return True
    return any(_wanted(part, senses) for part in parts)


def is_too_long(parts: list[Part], senses: Senses, most: int) -> bool:
    """Whether ``parts`` take more than ``most`` tokens."""
    changes = _changes(parts, senses, most)
    return any(value < _present(part, key) for part, key, value in changes)


def _present(part: Part, key: str) -> float:
    return part["meta"].get(key, FRAMES if key == "most_frames" else 0)


def _changes(
    parts: list[Part], senses: Senses, most: int | None
) -> list[tuple[Part, str, float]]:
    """What has another length than ``most`` tokens allow: the part, ``seconds`` or
    ``most_frames`` of its ``meta``, and how many it has to be.

    With 0 it is as long as a request may have it, with None as it is.
    """
    if most is None:
        return []
    found: list[tuple[Part, str, float]] = []
    for part in parts:
        if not (kind := kind_of(part)):
            continue
        sound = part["meta"].get("sound") if kind == VIDEO else part
        rest = most
        if kind == VIDEO:
            found.append((part, "seconds", _seconds(part, most)))
            shared = sound and senses.sound and senses.pictures and not senses.video
            rest = max(1, most // 2) if most and shared else most
            count = min(FRAMES, max(1, rest // PICTURE_TOKENS)) if rest else FRAMES
            found.append((part, "most_frames", count))
        if sound:
            found.append((sound, "seconds", _seconds(sound, rest)))
    return [one for one in found if one[2] != _present(one[0], one[1])]


def _seconds(part: Part, tokens: int) -> float:
    """How much of a recording ``tokens`` allow; 0 for what a request may have."""
    is_sound, meta = kind_of(part) == SOUND, part["meta"]
    longest, rate = (
        (SOUND_SECONDS, SOUND_TOKENS) if is_sound else (VIDEO_SECONDS, VIDEO_TOKENS)
    )
    if tokens:
        longest = min(longest, max(1, tokens // rate))
    return min(meta.get("looked_at", meta["seconds"]), longest)


def waits(parts: list[Part]) -> bool:
    """Whether something of ``parts`` is played once there is a converter."""
    metas = [part["meta"] for part in parts if kind_of(part)]
    inside = [meta["sound"]["meta"] for meta in metas if "sound" in meta]
    return any("needs" in meta for meta in [*metas, *inside])


def _wanted(part: Part, senses: Senses) -> list[tuple[Part, str]]:
    """Each part of ``part`` that is still to be made, and what: a kind, ``FRAME`` or
    ``SPECTROGRAM``."""
    kind = kind_of(part)
    if not kind:
        return []
    meta = part["meta"]
    if meta.get("needs") == _mark(senses):
        return []
    if kind in senses.played and not meta.get("failed"):
        made = part[part["type"]]["url"] and is_taken(part, senses.played)
        return [] if made else [(part, kind)]
    if kind == SOUND:
        drawn = senses.pictures and meta.get("frames", ()) is None
        return [(part, SPECTROGRAM)] * drawn
    frames = senses.pictures and meta["frames"] is None
    inside = _wanted(meta["sound"], senses) if "sound" in meta else []
    return [(part, FRAME)] * frames + inside


def _mark(senses: Senses) -> list[str]:
    """What a model takes, in the ``meta`` of a part that could not be made for it."""
    return [*sorted(senses.played), *(["image"] if senses.pictures else [])]


def filled(
    path: Path, parts: list[Part], senses: Senses, most: int | None = None
) -> None:
    """Put into ``parts`` what a model with these ``senses`` gets of ``path``, as long
    as ``most`` tokens allow.

    What cannot be made is marked, and the model gets what stands for it. What only
    lacked a converter is told and made anew once there is one.
    """
    if waits(parts) and converts():
        _look_again(path, parts)
    _set_lengths(path, parts, _changes(parts, senses, most))
    # What fails for a video is asked for again as its pictures and its sound.
    while wanted := [one for part in parts for one in _wanted(part, senses)]:
        for part, kind in wanted:
            meta = part["meta"]
            try:
                _check_same(path, meta)
                _MAKERS[kind](path, recording_of(path), part, senses)
                meta.pop("needs", None)
            except NeedsConverter as error:
                logger.info("A recording waits for a converter", error=str(error))
                meta["needs"] = _mark(senses)
            except (NotPlayable, OSError, ValueError, MemoryError) as error:
                logger.warning("A recording is not played", error=str(error))
                if kind in (FRAME, SPECTROGRAM):
                    meta["frames"] = []
                else:
                    meta["failed"] = True


def _set_lengths(
    path: Path, parts: list[Part], changes: list[tuple[Part, str, float]]
) -> None:
    """Take out what is to be made anew in another length.

    A file that is another one now cannot give more; what there is of it stays then.
    """
    metas = [part["meta"] for part in parts if kind_of(part)]
    try:
        if changes:
            _check_same(path, metas[0])
        is_same = True
    except (NotPlayable, OSError):
        is_same = False
    for part, key, value in changes:
        if not is_same and value > _present(part, key):
            continue
        meta = part["meta"]
        meta[key] = value
        meta.pop("needs", None)
        if key == "most_frames":
            _set_frames(meta, int(value))
        else:
            part[part["type"]]["url"] = ""
            meta["bytes"] = 0
            meta.pop("failed", None)


def _set_frames(meta: dict[str, Any], count: int) -> None:
    """Keep ``count`` of the pictures, evenly spread, or have more of them made."""
    frames = meta["frames"] or []
    if len(frames) <= count:
        meta["frames"] = None
        return
    kept = [int((at + 0.5) * len(frames) / count) for at in range(count)]
    meta["frames"] = [frames[at] for at in kept]
    meta["times"] = [meta["times"][at] for at in kept]


def _check_same(path: Path, meta: dict[str, Any]) -> None:
    stat = path.stat()
    if [stat.st_size, stat.st_mtime_ns] != meta["made_from"]:
        raise NotPlayable(f"{path.name} has changed since")


def _look_again(path: Path, parts: list[Part]) -> None:
    """Describe the file anew, or mark ``parts`` as failed when that cannot be."""
    metas = [part["meta"] for part in parts if kind_of(part)]
    try:
        _check_same(path, metas[0])
        parts[:] = described(path, *metas[0]["asked"])
    except (NotPlayable, OSError) as error:
        logger.warning("A recording is not played", error=str(error))
        for meta in [
            *metas,
            *(one["sound"]["meta"] for one in metas if "sound" in one),
        ]:
            meta.pop("needs", None)
            meta["failed"] = True
            if "frames" in meta:
                meta["frames"] = meta["frames"] or []


def _make_sound(path: Path, about: Recording, part: Part, senses: Senses) -> None:
    meta = part["meta"]
    raw, kind = playable_sound(
        path, about, meta["start"], meta["seconds"], senses.formats
    )
    part["input_audio"] = {"url": _inline(raw, sound_type(kind)), "format": kind}
    meta["bytes"] = len(raw)


def _make_video(path: Path, about: Recording, part: Part, _senses: Senses) -> None:
    meta = part["meta"]
    raw, mime = small_video(path, about, meta["start"], meta["seconds"])
    part["video_url"] = {"url": _inline(raw, mime)}
    meta["bytes"] = len(raw)


def _make_frames(path: Path, _about: Recording, part: Part, _senses: Senses) -> None:
    meta = part["meta"]
    found = frames_of(
        path, meta["start"], meta["looked_at"], meta.get("most_frames", FRAMES)
    )
    meta["times"] = [round(at, 2) for at, _ in found]
    meta["frames"] = [
        {
            "type": "image_url",
            "image_url": {"url": _inline(jpeg, "image/jpeg"), "detail": "low"},
            "meta": {
                "source_type": FRAME,
                "source_name": f"{path.stem} {clock(at).replace(':', '-')}",
            },
        }
        for at, jpeg in found
    ]


def _make_spectrogram(
    path: Path, _about: Recording, part: Part, _senses: Senses
) -> None:
    meta = part["meta"]
    seconds = meta.get("looked_at", meta["seconds"])
    jpeg, meta["shows"] = picture_of(path, meta["start"], seconds)
    drawn = {"source_type": SPECTROGRAM, "source_name": f"{path.stem} spectrogram"}
    url = {"url": _inline(jpeg, "image/jpeg"), "detail": "high"}
    meta["frames"] = [{"type": "image_url", "image_url": url, "meta": drawn}]


_MAKERS: dict[str, Callable[[Path, Recording, Part, Senses], None]] = {
    SOUND: _make_sound,
    VIDEO: _make_video,
    FRAME: _make_frames,
    SPECTROGRAM: _make_spectrogram,
}


def _text(said: str) -> Part:
    return {"type": "text", "text": said}


def _inline(raw: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def _length(seconds: float) -> str:
    long = f" ({clock(seconds)})" if seconds >= 60 else ""
    return f"{seconds:.2f} s{long}"


def _said(about: Recording) -> str:
    facts = ["Video" if about.is_video else "Sound"]
    if about.seconds:
        facts.append(_length(about.seconds))
    if about.width:
        facts.append(f"{about.width}x{about.height}")
    if about.is_video and about.codecs:
        facts.append("with sound" if about.channels else "without sound")
    if about.rate:
        heard = _CHANNELS.get(about.channels, f"{about.channels} channels")
        facts.append(f"{heard}, {about.rate} Hz")
    facts.append(_size(about.size))
    return f"{', '.join(facts)}."


def _size(count: int) -> str:
    if count < 1024 * 1024:
        return f"{max(count // 1024, 1)} KB"
    return f"{count / (1024 * 1024):.1f} MB"


def _loudness(loud: Loudness, start: float, seconds: float, whole: float) -> str:
    if loud.peak is None:
        said = "silent"
    else:
        lufs = f"{loud.lufs:.1f} LUFS" if loud.lufs is not None else "below -70 LUFS"
        if loud.lufs is None and seconds < _MEASURED_FROM_S:
            lufs = "too short to measure"
        said = f"{lufs}, true peak {loud.peak:.1f} dBFS"
    part = ""
    if start or start + seconds < whole - 0.5:
        part = f" from {clock(start)} to {clock(start + seconds)}"
    return f"Loudness{part}: {said}."


__all__ = ["FRAME", "NotPlayable", "described", "filled", "lacks", "waits"]
