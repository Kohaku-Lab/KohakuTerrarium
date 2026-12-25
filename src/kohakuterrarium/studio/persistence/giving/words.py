"""The name of the giver on what they said and did in a session.

The rows of a session tell its user from others and have no name for them. In a copy the
user is another person, so each of these rows says who it was.
"""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.core.memory.model import CREATURE, USER
from kohakuterrarium.session.given import SAID_BY
from kohakuterrarium.session.pearls.record import EVENT_TYPE, is_deletion
from kohakuterrarium.session.store.records.rooms import USER_SENDER, by_user

_WORDS = frozenset({"user_input", "user_message", "user_input_injected"})
_STOP = "activity:interrupt"


def named_event(event: dict[str, Any], name: str) -> dict[str, Any]:
    """``event`` as a row that says ``name`` for the user; itself when nothing changes.

    One that names an earlier giver keeps that name.
    """
    match event.get("type"):
        case kind if kind in _WORDS or (kind == _STOP and event.get("stopped_by")):
            return event if event.get(SAID_BY) else {**event, SAID_BY: name}
        case kind if kind == EVENT_TYPE:
            if event.get("made_by") != "user" or is_deletion(event):
                return event
            return {**event, "made_by": "creature", "by": name}
        case "memory_changed" if event.get("by") == USER:
            return {**event, "by": f"{CREATURE}:{name}"}
        case _ if event.get("channel"):
            return named_message(event, name)
    return event


def named_message(row: dict[str, Any], name: str) -> dict[str, Any]:
    """A channel message, or what tells of one, with ``name`` for the user."""
    changed = {}
    if by_user(row):
        changed["sender"] = name
    if row.get("from") == USER_SENDER:
        changed["from"] = name
    for part in ("quote", "notice"):
        inner = row.get(part)
        if isinstance(inner, dict) and (told := named_message(inner, name)) != inner:
            changed[part] = told
    return {**row, **changed} if changed else row


def last_said(events: Iterable[dict[str, Any]]) -> tuple[int, str] | None:
    """The last turn that a person began in ``events``, which have names, and who."""
    turns = [
        (event["turn_index"], event[SAID_BY])
        for event in events
        if event.get("type") == "user_message" and event.get("turn_index")
    ]
    return max(turns, key=lambda one: one[0], default=None)


__all__ = ["last_said", "named_event", "named_message"]
