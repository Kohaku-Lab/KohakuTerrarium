"""Who spoke to a Gems in a group, until something of it is seen there.

An entry of ``GemState.asked`` is a letter from a place in which somebody spoke to the
Gems: its number in the news, the place, and what was said to it. One from a channel of
its own session (``room``) is no news and has the number 0; one from a room of another
session is news ``by_user``, for only the user calls it there.
"""

from collections.abc import Sequence
from functools import partial
from typing import Any

from kohakuterrarium.studio.gems.record.model import GemState
from kohakuterrarium.studio.gems.talk.reasons import UNANSWERED
from kohakuterrarium.studio.manage.record.calls import Calls

# So much of what somebody said to it is told again when it did not answer.
ASKED_CHARS = 200


def note(state: GemState, letter: dict[str, Any]) -> None:
    """Remember a letter if it has something that was said to the Gems."""
    if letter.get("asked_by"):
        kept = ("seq", "place", "asked_by", "asked")
        entry = {key: letter[key] for key in kept}
        if letter.get("user_asks"):
            entry["user_asks"] = True
        if letter.get("room"):
            entry |= {"room": True, "by_user": True}
        state.asked.append(entry)


def note_room(state: GemState, place: str, sender: str, asked: str) -> None:
    """Remember what was said to the Gems in a channel of its own session, which a turn
    of it has read and not answered there."""
    state.asked.append(
        {"seq": 0, "place": place, "asked_by": [sender], "asked": asked, "room": True}
    )


def answered(state: GemState, place: str, held_for: Sequence[str] = ()) -> None:
    """The Gems has done something in ``place``: what it was given from there is over.

    The machines ``held_for`` get what it wrote later.
    """
    state.asked = [
        one
        for one in state.asked
        if one["place"] != place or not is_given(state, one["seq"])
    ]
    Calls(state.called_into).answered(place, held_for, partial(is_given, state))


def take_unanswered(state: GemState) -> list[dict[str, Any]]:
    """What a finished turn has read and left without an answer, as news; each once."""
    read = [one for one in state.asked if is_read(state, one["seq"])]
    state.asked = [one for one in state.asked if one not in read]
    return [
        _news(place, [one for one in read if one["place"] == place])
        for place in dict.fromkeys(one["place"] for one in read)
    ]


def _news(place: str, letters: list[dict[str, Any]]) -> dict[str, Any]:
    names = dict.fromkeys(name for one in letters for name in one["asked_by"])
    return {
        "kind": UNANSWERED,
        "wake": True,
        "place": place,
        "session": place,
        "title": "",
        "path": "",
        "room": any(one.get("room") for one in letters),
        "by_user": any(one.get("by_user") for one in letters),
        "askers": list(names),
        "user_asks": all(one.get("user_asks") for one in letters),
        "creature": ", ".join(names),
        "text": "\n".join(one["asked"] for one in letters),
    }


def is_given(state: GemState, seq: int) -> bool:
    """Whether a turn was given this piece of news, also one that still runs."""
    return seq <= state.news_tried or seq in state.news_handed


def is_read(state: GemState, seq: int) -> bool:
    """Whether a turn that has it is over, or runs and was handed it."""
    return seq <= state.news_seen or seq in state.news_handed


__all__ = [
    "ASKED_CHARS",
    "answered",
    "is_given",
    "is_read",
    "note",
    "note_room",
    "take_unanswered",
]
