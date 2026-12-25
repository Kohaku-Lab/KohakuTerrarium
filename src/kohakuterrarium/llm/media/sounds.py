"""Sounds in a message: which a model takes, and how a request carries them."""

import base64
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ArtifactDeletedError, KTError
from kohakuterrarium.llm.model_registry import hears_sounds

SOUND = "input_audio"
# The name of each kind in a request: every model that hears takes the first two.
_EVERYWHERE = {
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/wav": "wav",
    "audio/wave": "wav",
    "audio/vnd.wave": "wav",
    "audio/x-wav": "wav",
}
ALL_SOUNDS = {
    **_EVERYWHERE,
    "audio/aac": "aac",
    "audio/aiff": "aiff",
    "audio/x-aiff": "aiff",
    "audio/flac": "flac",
    "audio/x-flac": "flac",
    "audio/ogg": "ogg",
}


def sound_types(llm: Any, model: str) -> dict[str, str]:
    """The kinds of sound that ``model`` gets through ``llm``, with their names there."""
    takes = getattr(llm, "takes_sounds", None)
    if not callable(takes) or not takes() or not hears_sounds(model):
        return {}
    return ALL_SOUNDS if "gemini" in model.lower() else _EVERYWHERE


def sound_part(address: str, form: str, instead: str) -> dict[str, Any]:
    """The sound at ``address``; ``instead`` is what a model reads that does not get it."""
    return {
        "type": SOUND,
        SOUND: {"url": address, "format": form},
        "meta": {"instead": instead},
    }


def is_sound(part: Any) -> bool:
    return isinstance(part, dict) and part.get("type") == SOUND


def _edited(
    messages: list[dict[str, Any]], change: Callable[[dict[str, Any]], dict[str, Any]]
) -> list[dict[str, Any]]:
    out = []
    for message in messages:
        content = message.get("content")
        if isinstance(content, list) and any(map(is_sound, content)):
            content = [change(one) if is_sound(one) else one for one in content]
            message = {**message, "content": content}
        out.append(message)
    return out


def without_sounds(
    messages: list[dict[str, Any]], forms: frozenset[str]
) -> list[dict[str, Any]]:
    """``messages`` with words in the place of every sound that is not of ``forms``."""

    def told(part: dict[str, Any]) -> dict[str, Any]:
        if part[SOUND]["format"] in forms:
            return part
        return {"type": "text", "text": part["meta"]["instead"]}

    return _edited(messages, told)


def with_sound_data(
    messages: list[dict[str, Any]], path_of: Callable[[str], Path | None]
) -> list[dict[str, Any]]:
    """``messages`` with the content of each sound; words stand for a lost one (blocking)."""

    def filled(part: dict[str, Any]) -> dict[str, Any]:
        sound = part[SOUND]
        if "url" not in sound:
            return part
        try:
            data = path_of(sound["url"]).read_bytes()
        except ArtifactDeletedError:
            return {"type": "text", "text": "[The user deleted this sound.]"}
        except (AttributeError, KTError, OSError, ValueError):
            return {"type": "text", "text": "[The file of this sound is gone.]"}
        encoded = base64.b64encode(data).decode("ascii")
        return {"type": SOUND, SOUND: {"data": encoded, "format": sound["format"]}}

    return _edited(messages, filled)


__all__ = [
    "ALL_SOUNDS",
    "SOUND",
    "is_sound",
    "sound_part",
    "sound_types",
    "with_sound_data",
    "without_sounds",
]
