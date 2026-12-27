"""Sounds and videos in a request: which of them a model gets, and what the others become.

A part KT made is ``{"type": "input_audio", "input_audio": {"url", "format"}}`` or
``{"type": "video_url", "video_url": {"url"}}``. Its ``meta`` has ``bytes``, ``start``,
``seconds`` and ``of``, the length of the whole recording, and ``needs`` while only a
converter is missing. That of a video also has ``frames``, pictures from it, with their
``times``, and its ``sound``. Both have ``looked_at``, the seconds that the words and
pictures are about. The ``frames`` of a sound are its spectrogram, and ``shows``
says how that is read.

What takes ``SOUND`` takes WAV and MP3; another format of it is a kind of its own, such
as ``audio/ogg``.
"""

from collections.abc import Collection, Iterable
from itertools import count
from typing import Any

SOUND, VIDEO = "audio", "video"
PLAYED = frozenset({SOUND, VIDEO})
PART_TYPES = {"input_audio": SOUND, "video_url": VIDEO}
# Services take 20 MB for a request, 20 minutes of sound, and base64 adds a third.
REQUEST_BYTES = 10 * 1024 * 1024
REQUEST_SECONDS = 20 * 60
# What a second takes at the services that tell it.
SOUND_TOKENS, VIDEO_TOKENS = 32, 300

_NOT_HEARD = "[You do not hear sounds, so it is not played to you.]"
_NOT_SEEN = "[You see neither videos nor pictures, so it is not shown to you.]"
_NOT_PLAYED = "[It could not be prepared for you.]"
_NO_CONVERTER = (
    "[Not played to you: this computer has nothing that opens, cuts or converts it. "
    "KT has told the user how to get that; once it is there, you get this by itself.]"
)
_NO_MORE = (
    "[Not played here: a request holds only so much sound and video. "
    "The read tool plays it.]"
)

# The sounds that every service with a place for sounds takes.
_PLAIN = {"wav": "audio/wav", "mp3": "audio/mpeg"}

Part = dict[str, Any]


def sound_type(name: str) -> str:
    """The media type of a sound by the name of its format."""
    return _PLAIN.get(name) or f"audio/{name}"


def kind_of(part: Any) -> str:
    """``SOUND``, ``VIDEO``, or empty for any other part."""
    return PART_TYPES.get(part.get("type"), "") if isinstance(part, dict) else ""


def is_taken(part: Part, kinds: Collection[str]) -> bool:
    """Whether what takes ``kinds`` takes a sound or a video as it is in ``part``."""
    kind = kind_of(part)
    if kind != SOUND:
        return kind in kinds
    name = part["input_audio"].get("format") or "mp3"
    return SOUND in kinds and (name in _PLAIN or sound_type(name) in kinds)


def played_in(messages: Iterable[Part]) -> list[Part]:
    """The sounds and videos of ``messages``."""
    return [
        part
        for message in messages
        if isinstance(message.get("content"), list)
        for part in message["content"]
        if kind_of(part) in PLAYED
    ]


def clock(seconds: float) -> str:
    """A time in a recording: ``0:05``, ``0:05.5`` or ``1:02:10``."""
    whole, tenth = divmod(round(seconds * 10), 10)
    minutes, rest = divmod(whole, 60)
    hours, minutes = divmod(minutes, 60)
    said = f"{hours}:{minutes:02}:{rest:02}" if hours else f"{minutes}:{rest:02}"
    return f"{said}.{tenth}" if tenth else said


def as_taken(
    messages: list[Part], kinds: Collection[str], *, pictures: bool = True
) -> list[Part]:
    """``messages`` for a model that takes ``kinds``: pictures from a video, or words, stand
    for what it does not take."""
    return _replaced(
        messages,
        lambda part: [*_range(part, kinds), *_taken(part, kinds, pictures)],
    )


def only_kinds(messages: list[Part], kinds: Collection[str]) -> list[Part]:
    """What :func:`as_taken` made, once more for a way that takes fewer ``kinds``."""
    return _replaced(messages, lambda part: _taken(part, kinds, True))


def within_request(messages: list[Part]) -> list[Part]:
    """``messages`` without what was played before, once it is too much for a request.

    All of it goes at once, so the next requests begin alike.
    """
    first = first_played(played_in(messages))
    if not first:
        return messages
    left = count()
    return _replaced(
        messages, lambda part: [_text(_NO_MORE)] if next(left) < first else [part]
    )


def first_played(played: Iterable[Part]) -> int:
    """The place of the first of ``played`` that :func:`within_request` keeps."""
    size = seconds = 0.0
    first = 0
    for at, part in enumerate(played):
        meta = part.get("meta") or {}
        size += meta.get("bytes") or 0
        seconds += meta.get("seconds") or 0
        if at and (size > REQUEST_BYTES or seconds > REQUEST_SECONDS):
            first, size, seconds = at, meta.get("bytes") or 0, meta.get("seconds") or 0
    return first


def played_to(parts: Iterable[Any], kinds: Collection[str]) -> list[Part]:
    """The sounds and videos among ``parts`` as what takes ``kinds`` gets them."""
    out = []
    for part in parts:
        if (kind := kind_of(part)) and kind in kinds:
            out.append(part)
        elif kind == VIDEO and (sound := (part.get("meta") or {}).get("sound")):
            out += played_to([sound], kinds)
    return out


def played_tokens(parts: Iterable[Any], kinds: Collection[str]) -> int:
    """About how many tokens the sounds and videos among ``parts`` take."""
    size = 0.0
    for part in played_to(parts, kinds):
        rate = SOUND_TOKENS if kind_of(part) == SOUND else VIDEO_TOKENS
        size += rate * ((part.get("meta") or {}).get("seconds") or 0)
    return int(size)


def chat_part(part: Part) -> Part:
    """A sound or a video as Chat Completions has it; one still to be read stays."""
    kind = part["type"]
    held = part[kind]
    url = held.get("url") if isinstance(held, dict) else None
    if kind != "input_audio" or not url or not url.startswith("data:"):
        return {"type": kind, kind: held}
    sound = {"data": url.partition(",")[2], "format": held["format"]}
    return {"type": kind, kind: sound}


def sound_url(part: Part) -> str:
    """The bytes of a sound as a data URL, whichever way ``part`` has them."""
    held = part.get("input_audio") or {}
    if url := held.get("url") or held.get("audio_url"):
        return url
    mime = sound_type(held.get("format") or "mp3")
    return f"data:{mime};base64,{held.get('data') or ''}"


def _content(message: Part) -> list[Any]:
    content = message.get("content")
    return content if isinstance(content, list) else []


def _replaced(messages: list[Part], change: Any) -> list[Part]:
    """``messages`` with ``change`` of each sound and video in its place."""
    out, changed = [], False
    for message in messages:
        if not isinstance(message.get("content"), list):
            out.append(message)
            continue
        parts: list[Any] = []
        for part in _content(message):
            parts += change(part) if kind_of(part) else [part]
        if parts != _content(message):
            message, changed = {**message, "content": parts}, True
        out.append(message)
    return out if changed else messages


def _text(said: str) -> Part:
    return {"type": "text", "text": said}


def _taken(part: Part, kinds: Collection[str], pictures: bool) -> list[Part]:
    kind, meta = kind_of(part), part.get("meta")
    # One that a program put into a request itself goes as it is.
    if meta is None or (is_taken(part, kinds) and part[part["type"]].get("url")):
        return [part]
    not_played = _NO_CONVERTER if meta.get("needs") else _NOT_PLAYED
    if kind == SOUND:
        out = [_text(not_played if kind in kinds else _NOT_HEARD)]
        if pictures and meta.get("frames"):
            until = clock(meta["start"] + meta.get("looked_at", meta["seconds"]))
            said = (
                f"Its spectrogram, {clock(meta['start'])} to {until}: {meta['shows']}."
            )
            out += [_text(said), *meta["frames"]]
        return out
    if pictures and meta.get("frames"):
        times = ", ".join(map(clock, meta.get("times") or ()))
        out = [_text(f"Pictures from it, at {times}:"), *meta["frames"]]
    else:
        out = [_text(not_played if pictures or kind in kinds else _NOT_SEEN)]
    if (sound := meta.get("sound")) and SOUND in kinds:
        out += [_text("Its sound:"), *_range(sound, kinds), sound]
        out[-1:] = _taken(sound, kinds, pictures)
    return out


def _range(part: Part, kinds: Collection[str]) -> list[Part]:
    """Which part of a recording is played, when it is not all of it."""
    if kind_of(part) not in kinds:
        return []
    meta = part.get("meta") or {}
    start, seconds, whole = (meta.get(key) or 0 for key in ("start", "seconds", "of"))
    if start < 0.5 and start + seconds > whole - 0.5:
        return []
    said = f"Played to you: {clock(start)} to {clock(start + seconds)}."
    if start + seconds <= whole - 0.5:
        said += (
            f" The read tool goes on with offset={int(start + seconds)}, in seconds."
        )
    return [_text(said)]


__all__ = [
    "PART_TYPES",
    "PLAYED",
    "SOUND",
    "VIDEO",
    "as_taken",
    "chat_part",
    "clock",
    "first_played",
    "is_taken",
    "kind_of",
    "only_kinds",
    "played_in",
    "played_to",
    "played_tokens",
    "sound_type",
    "sound_url",
    "within_request",
]
