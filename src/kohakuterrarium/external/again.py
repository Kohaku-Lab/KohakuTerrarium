"""What an outside agent that takes its seat again is told of the time before."""

from collections.abc import Collection
from typing import Any

#: How far back it is looked for the words.
LOOK_BACK = 60
_USER, _OTHER, _OWN = "user", "other", "own"
#: So many messages of each, and so many letters of one.
_ROOM = {_USER: 3, _OTHER: 2, _OWN: 4}
_LETTERS = {_USER: 800, _OTHER: 250, _OWN: 300}
_ELSEWHERE = (
    "You were in another conversation then ({agent}, in {folder}); what was asked and "
    "found out only there is not in this one.\n"
)
_GO_ON = (
    "Look how far that work is: go on with what is open, or tell whoever gave it that "
    "it is done. `kt-link read --last 40` has more of it."
)


def told_again(
    messages: list[dict[str, Any]], body: dict[str, Any], open_work: str = ""
) -> dict[str, Any]:
    """The answer to the request ``again``: the last words, and what to do with them.

    ``messages`` are the newest as ``read`` gives them. ``body`` has the ids it reads as
    news anyway (``without``), who sat there (``before``) and the conversation it is in ``now``.
    """
    said = _last_words(messages, body.get("without") or ())
    before = body.get("before") or {}
    parts = [f"{open_work}\n"] if open_work else []
    if before.get("agent") and before["agent"] != body.get("now"):
        folder = before.get("folder") or "a folder that is not known"
        parts.append(_ELSEWHERE.format(agent=before["agent"], folder=folder))
    return {"messages": said, "text": "".join([*parts, _GO_ON])}


def _last_words(
    messages: list[dict[str, Any]], without: Collection[str]
) -> list[dict[str, Any]]:
    kept, room = [], dict(_ROOM)
    for message in reversed(messages):
        who = _USER if message["from"] == _USER else _OTHER
        who = _OWN if message["own"] else who
        comes_or_goes = message.get("kind") in ("joined", "left")
        if comes_or_goes or message["id"] in without or not room[who]:
            continue
        room[who] -= 1
        text = message["text"].strip()
        if len(text) > _LETTERS[who]:
            text = f"{text[: _LETTERS[who]]}..."
        kept.append({**message, "text": text})
    return kept[::-1]


__all__ = ["LOOK_BACK", "told_again"]
