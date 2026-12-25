"""How much of the files of one message fits, for what is said before it is sent.

The web page has the same in ``fitting.js``.
"""

from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.given.played.recording import SOUND_SECONDS, VIDEO_SECONDS
from kohakuterrarium.core.given.share import left_beside, split
from kohakuterrarium.llm.media.played import SOUND_TOKENS, VIDEO_TOKENS
from kohakuterrarium.llm.room import PICTURE_TOKENS, Room


@dataclass(frozen=True)
class Fits:
    """What a message brings at most: seconds of each sound and of each video, pages of
    each PDF, and pictures. None is without a limit."""

    heard: float | None = None
    watched: float | None = None
    pages: int | None = None
    pictures: int | None = None


def fitting_rules(room: Room) -> dict[str, Any]:
    """What :func:`fits` goes by for a model with ``room``.

    ``tokens`` are those for all files and pictures beside a short message, 0 without a
    limit; ``picture`` is what one takes. ``heard`` and ``watched`` are the seconds of one
    recording at most and what a second takes.
    """
    return {
        "tokens": left_beside(room, 1) if room.small else 0,
        "picture": PICTURE_TOKENS,
        "heard": [SOUND_SECONDS, SOUND_TOKENS],
        "watched": [VIDEO_SECONDS, VIDEO_TOKENS],
    }


def fits(rules: dict[str, Any], files: int, pictures: int) -> Fits:
    """What a message with so many ``files`` and ``pictures`` brings of each.

    ``rules`` are those of ``given_rules``; an older machine tells nothing of this.
    """
    if not (known := rules.get("fits")):
        return Fits()
    if not known["tokens"]:
        return Fits(known["heard"][0], known["watched"][0])
    sees = rules.get("pictures", True)
    of_file, shown = split(known["tokens"], files, pictures if sees else 0)
    heard, watched = (
        min(most, max(1, of_file // rate))
        for most, rate in (known["heard"], known["watched"])
    )
    pages = max(1, of_file // known["picture"]) if sees else None
    return Fits(heard, watched, pages, shown if sees else None)


__all__ = ["Fits", "fits", "fitting_rules"]
