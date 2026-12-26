"""A recording that came as a file, such as a voice message of a chat app, written down."""

import asyncio
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.core.given.played.facts import recording_of, sound_of
from kohakuterrarium.core.given.played.recording import NotPlayable
from kohakuterrarium.llm.voice.service import VoiceError
from kohakuterrarium.llm.voice.sound import RATE, Sound
from kohakuterrarium.studio.voice.heard import write_down
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.media_types import media_type

np = deferred_module("numpy")

logger = get_logger(__name__)

# What is longer is no message but a file about something.
LONGEST_S = 10 * 60


def _at_rate(samples: Any, rate: int) -> Any:
    """``samples`` with :data:`RATE` a second, without what is too high for that."""
    if rate > RATE:
        width = round(rate / RATE)
        samples = np.convolve(samples, np.ones(width) / width, mode="same")
    times = np.arange(int(len(samples) * RATE / rate)) * (rate / RATE)
    return np.interp(times, np.arange(len(samples)), samples)


def spoken_sound(path: Path) -> Sound | None:
    """The sound of ``path`` as models for speech take it, None for a file that is none or
    is longer than a message. Raises :class:`NotPlayable` where nothing here opens it
    (blocking)."""
    if not media_type(path).startswith("audio/"):
        return None
    about = recording_of(path)
    if about.is_video or about.seconds > LONGEST_S:
        return None
    pieces = list(sound_of(path).samples(path, 0, about.seconds or LONGEST_S))
    if not pieces:
        return None
    one_channel = np.concatenate([piece.mean(axis=0) for _, piece in pieces])
    samples = _at_rate(one_channel, pieces[0][0])
    return Sound.of(np.clip(samples, -1, 1) * 32767)


async def words_of_file(
    path: Path,
    *,
    user_id: int | None = None,
    here: Iterable[object] = (),
    language: str = "",
) -> str | None:
    """What is said in the sound ``path``, "" for nothing; None when it cannot be written
    down now, or is no spoken message. ``here`` are names that may be said in it."""
    try:
        sound = await asyncio.to_thread(spoken_sound, path)
        if sound is None:
            return None
        said = await write_down(
            sound.data, user_id=user_id, here=here, language=language
        )
    except VoiceError as exc:
        if exc.code == "silent":
            return ""
        logger.info("A voice message was not written down", error=str(exc))
        return None
    except (NotPlayable, ValueError, OSError) as exc:
        logger.info("A voice message was not opened", error=str(exc))
        return None
    return said["text"]


__all__ = ["LONGEST_S", "spoken_sound", "words_of_file"]
