"""Who wrote what the user said in a copy that somebody gave (requires blocking).

A message of the user has no name, for it is "you" to whoever reads it. In the copy of
another person it gets one: ``written_by`` in the events of a creature, and the name as
the sender where the user is one of several.
"""

from collections.abc import Mapping
from typing import Any

from kohakuterrarium.session.given import WRITTEN_BY
from kohakuterrarium.session.history.speaker import USER_NAMES
from kohakuterrarium.session.pearls.record import EVENT_TYPE
from kohakuterrarium.session.vault.io import read_prefix, write_rows

_TYPED = frozenset({"user_input", "user_message", "user_input_injected"})


def sign(store: Any, name: str) -> dict[str, int]:
    """Give what the user said so far the ``name``; earlier names stay.

    Returns the last turn of the user in the conversation of each creature.
    """
    turns: dict[str, int] = {}
    changed = []
    for key, event in read_prefix(store.events, what="event to sign"):
        agent = _text(key).rpartition(":")[0]
        turn = event.get("turn_index")
        if event.get("type") in _TYPED and isinstance(turn, int):
            turns[agent] = max(turn, turns.get(agent, 0))
        if (signed := _event_by(event, name)) != event:
            changed.append((key, signed))
    write_rows(store.events, changed, what="signed event")
    said = [
        (key, signed)
        for key, row in read_prefix(store.channels, what="channel message to sign")
        if (signed := _message_by(row, name)) != row
    ]
    write_rows(store.channels, said, what="signed channel message")
    return turns


def _text(key: bytes | str) -> str:
    return key.decode("utf-8", "replace") if isinstance(key, bytes) else key


def _event_by(event: dict[str, Any], name: str) -> dict[str, Any]:
    kind = event.get("type")
    if kind in _TYPED:
        return {WRITTEN_BY: name, **event}
    if kind == EVENT_TYPE and event.get("made_by") == "user":
        return {"by": name, **event}
    if kind == "inbound_message" and isinstance(event.get("notice"), Mapping):
        return {**event, "notice": _message_by(event["notice"], name)}
    return event


def _message_by(message: Any, name: str) -> Any:
    """A message with several senders, also the one it answers, with ``name`` for the user's."""
    if not isinstance(message, Mapping):
        return message
    signed = dict(message)
    if message.get("sender") in USER_NAMES and not message.get("sender_id"):
        signed["sender"] = name
    if isinstance(message.get("quote"), Mapping):
        signed["quote"] = _message_by(message["quote"], name)
    return signed


__all__ = ["sign"]
