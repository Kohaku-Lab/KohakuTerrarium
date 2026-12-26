"""Reading aloud with the voices that packages bring."""

import asyncio
from typing import Any

from kohakuterrarium.llm.voice.packages import package_services
from kohakuterrarium.llm.voice.service import (
    Caller,
    VoiceError,
    told_as_voice_error,
)


def voices(user_id: int | None = None) -> list[dict[str, Any]]:
    """Every voice of every package. Requires blocking."""
    caller = Caller(user_id)
    return [
        {
            "selector": f"{name}/{voice.id}",
            "name": voice.title,
            "service": title,
            "language": voice.language,
            "note": voice.note,
            "available": voice.ready,
        }
        for name, (title, service) in package_services().items()
        for voice in service.voices(caller)
    ]


async def read_aloud(
    text: str, selector: str, language: str, user_id: int | None = None
) -> bytes:
    """``text`` as a sound file, in the voice ``service/voice``."""
    name, _, voice = selector.partition("/")
    services = await asyncio.to_thread(package_services)
    if name not in services:
        raise VoiceError(f"There is no voice {selector!r}", "no_model")
    with told_as_voice_error(name):
        return await services[name][1].say(text, voice, language, Caller(user_id))


__all__ = ["read_aloud", "voices"]
