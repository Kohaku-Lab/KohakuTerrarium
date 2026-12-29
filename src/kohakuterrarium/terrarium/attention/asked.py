"""Whether a channel message is for one creature, which is to answer it."""

from typing import Any

from kohakuterrarium.terrarium.attention.rule import ALL


def is_asked(message: Any, creature_id: str) -> bool:
    """Whether ``message`` names the creature or answers it.

    Of the user's also one for everybody, or for this creature alone.
    """
    marks = message.attention or {}
    named, now = marks.get("named") or (), marks.get("now") or ()
    if named != ALL and creature_id in named:
        return True
    by_user = message.sender_id is None
    return by_user and (named == ALL or not named and list(now) == [creature_id])


__all__ = ["is_asked"]
