"""Who spoke to a Gems in a group, until something of it is seen there.

An entry of ``GemState.asked`` is a letter from a place in which somebody spoke to the
Gems: its number in the news, the place, and what was said to it. One from a channel of
its own session (``room``) is no news and has the number 0.
"""

from typing import Any

from kohakuterrarium.studio.gems.record.model import GemState
from kohakuterrarium.studio.gems.talk.reasons import UNANSWERED

# So much of what somebody said to it is told again when it did not answer.
ASKED_CHARS = 200


def note(state: GemState, letter: dict[str, Any]) -> None:
    """Remember a letter if it has something that was said to the Gems."""
    if letter.get("asked_by"):
        kept = ("seq", "place", "asked_by", "asked")
        state.asked.append({key: letter[key] for key in kept})


def note_room(state: GemState, place: str, sender: str, asked: str) -> None:
    """Remember what was said to the Gems in a channel of its own session, which a turn
    of it has read and not answered there."""
    state.asked.append(
        {"seq": 0, "place": place, "asked_by": [sender], "asked": asked, "room": True}
    )


def answered(state: GemState, place: str) -> None:
    """The Gems has done something in ``place``: what it was given from there is over."""
    state.asked = [
        one for one in state.asked if one["place"] != place or not _given(state, one)
    ]


def take_unanswered(state: GemState) -> list[dict[str, Any]]:
    """What a finished turn has read and left without an answer, as news; each once."""
    read = [
        one
        for one in state.asked
        if one["seq"] <= state.news_seen or one["seq"] in state.news_handed
    ]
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
        "creature": ", ".join(names),
        "text": "\n".join(one["asked"] for one in letters),
    }


def _given(state: GemState, letter: dict[str, Any]) -> bool:
    """Whether a turn was given the letter, also one that still runs."""
    return letter["seq"] <= state.news_tried or letter["seq"] in state.news_handed


__all__ = ["ASKED_CHARS", "answered", "note", "note_room", "take_unanswered"]
