"""One recording from its samples to the text in the message box."""

import asyncio
from collections.abc import Iterable
from dataclasses import replace

from kohakuterrarium.llm.voice.choice import VoiceChoice, choice_for
from kohakuterrarium.llm.voice.service import (
    Caller,
    Heard,
    VoiceError,
    told_as_voice_error,
)
from kohakuterrarium.llm.voice.sound import Sound
from kohakuterrarium.llm.voice.words import is_echo, recites, tidy
from kohakuterrarium.llm.voice.written.chinese import in_script_of, with_gaps


async def hear(
    sound: Sound,
    *,
    words: Iterable[object] = (),
    language: str = "",
    script: str = "",
    caller: Caller = Caller(),
    choice: VoiceChoice | None = None,
) -> tuple[str, VoiceChoice]:
    """What is said in ``sound``, and which model heard it.

    ``words`` are names that may occur. ``language`` is the spoken one, empty when the
    model has to find out; Chinese is written in the characters of ``script``, the
    language of the page. Raises :class:`VoiceError`.
    """
    if await asyncio.to_thread(lambda: sound.is_silent):
        raise VoiceError("Nothing can be heard in the recording", "silent")
    if choice is None:
        choice = await asyncio.to_thread(choice_for, caller)
    names = tidy(words)
    heard = []
    for part in await asyncio.to_thread(
        lambda: list(sound.cut(choice.service.longest_s))
    ):
        if part.is_silent:
            continue
        asked = Heard(part, choice.model.id, names, language, caller)
        with told_as_voice_error(choice.provider):
            text = await choice.service.hear(asked)
            if recites(text or "", names) and not is_echo(text, names):
                text = await choice.service.hear(replace(asked, words=()))
        if text and not is_echo(text, names):
            heard.append(text.strip())
    said = with_gaps(_joined(heard))
    text = await asyncio.to_thread(in_script_of, said, script or language)
    if not text:
        raise VoiceError("No words can be heard in the recording", "silent")
    return text, choice


def _joined(parts: list[str]) -> str:
    """The parts of a long recording; Chinese and Japanese have no space between them."""
    text = ""
    for part in parts:
        gap = " " if text and text[-1].isascii() and part[:1].isascii() else ""
        text += gap + part
    return text


__all__ = ["hear"]
