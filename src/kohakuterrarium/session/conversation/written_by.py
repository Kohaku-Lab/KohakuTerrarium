"""Who wrote what the user said and did in a copy that somebody gave (requires blocking).

A message of the user has no name, for it is "you" to whoever reads it. In the copy of
another person it gets one: ``written_by`` in the events of a creature, and the name as
the sender or maker where the user is one of several.
"""

from collections.abc import Mapping
from typing import Any

from kohakuterrarium.core.memory.model import CREATURE, USER
from kohakuterrarium.session.given import WRITTEN_BY
from kohakuterrarium.session.history.speaker import USER_NAMES
from kohakuterrarium.session.pearls.record import EVENT_TYPE, counts_everywhere
from kohakuterrarium.session.store.events.tally import event_failed
from kohakuterrarium.session.vault.io import key_text, read_prefix, write_rows

_TYPED = frozenset({"user_input", "user_message", "user_input_injected"})
_STOP = "activity:interrupt"
_CALL_ENDS = frozenset({"tool_result", "subagent_result", "subagent_tool"})


def sign(store: Any, name: str) -> dict[str, dict[str, Any]]:
    """Give what the user said and did so far the ``name``; earlier names stay.

    Returns the last ``turn`` of the user in the conversation of each creature, and
    ``by`` whom it is.
    """
    turns: dict[str, dict[str, Any]] = {}
    changed = []
    for key, event in read_prefix(store.events, what="event to sign"):
        if (signed := named_event(event, name)) != event:
            changed.append((key, signed))
        agent = key_text(key).rpartition(":")[0]
        turn = event.get("turn_index")
        if event.get("type") in _TYPED and isinstance(turn, int):
            if turn >= turns.get(agent, {"turn": 0})["turn"]:
                turns[agent] = {"turn": turn, "by": signed[WRITTEN_BY]}
    write_rows(store.events, changed, what="signed event")
    said = [
        (key, signed)
        for key, row in read_prefix(store.channels, what="channel message to sign")
        if (signed := _message_by(row, name)) != row
    ]
    write_rows(store.channels, said, what="signed channel message")
    return turns


def named_event(event: dict[str, Any], name: str) -> dict[str, Any]:
    """``event`` with ``name`` for the user; one that names an earlier giver stays."""
    match event.get("type"):
        case kind if kind in _TYPED or (kind == _STOP and event.get("stopped_by")):
            return {**event, WRITTEN_BY: event.get(WRITTEN_BY) or name}
        case kind if kind in _CALL_ENDS and _failed(event):
            return {**event, WRITTEN_BY: event.get(WRITTEN_BY) or name}
        case kind if kind == EVENT_TYPE:
            if event.get("made_by") != "user" or counts_everywhere(event):
                return event
            return {**event, "made_by": "creature", "by": event.get("by") or name}
        case "memory_changed" if event.get("by") == USER:
            return {**event, "by": f"{CREATURE}:{name}"}
        case "inbound_message":
            return _message_by(event, name)
        case _ if event.get("channel"):
            return _message_by(event, name)
    return event


def _failed(event: dict[str, Any]) -> bool:
    """Whether a call ended otherwise than it should; the user may have refused it."""
    return event_failed(event) or event.get("activity") == "tool_error"


def _message_by(message: dict[str, Any], name: str) -> dict[str, Any]:
    """A message with several senders, or what tells of one, with ``name`` for the user's.

    So is the one that it answers.
    """
    signed = dict(message)
    if message.get("sender") in USER_NAMES and not message.get("sender_id"):
        signed["sender"] = name
    notice = message.get("notice")
    by_creature = isinstance(notice, Mapping) and notice.get("sender_id")
    if message.get("from") in USER_NAMES and message.get("channel") and not by_creature:
        signed["from"] = name
    for part in ("quote", "notice"):
        if isinstance(message.get(part), Mapping):
            signed[part] = _message_by(message[part], name)
    return signed


__all__ = ["named_event", "sign"]
