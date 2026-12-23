"""The order of keys in saved messages, which KohakuVault does not keep.

A provider gets the parts, the tool calls and its own fields of a message back as
they were, and its prompt cache applies only to the same bytes. The order is saved
beside the values; a reader that does not know it finds the values unchanged.
"""

from collections.abc import Collection, Iterator
from typing import Any

from kohakuterrarium.llm.message import ASSISTANT_STATE_KEYS

FIELD = "_kt_key_order"
# Built anew from its parts for every request, or never sent.
_REBUILT = frozenset({"role", "name", "tool_call_id", "metadata", FIELD})
_OF_EVENTS = frozenset({*ASSISTANT_STATE_KEYS, "args", "content"})

# For each dict that is met, its keys as places in the sorted keys; 0 when sorted.
Order = list[list[int] | int]


def keep_message_order(message: dict[str, Any]) -> dict[str, Any]:
    """``message`` to save, with the order of its keys where that would be lost."""
    return _kept(message, message.keys() - _REBUILT)


def message_in_order(message: dict[str, Any]) -> dict[str, Any]:
    """A saved message as :func:`keep_message_order` got it."""
    return _in_order(message, message.keys() - _REBUILT)


def keep_event_order(event: Any) -> Any:
    """``event`` to save, with the order of keys in what a request is made of."""
    if not isinstance(event, dict):
        return event
    if isinstance(message := event.get("message"), dict):
        event = {**event, "message": keep_message_order(message)}
    return _kept(event, event.keys() & _OF_EVENTS)


def event_in_order(event: Any) -> Any:
    """A saved event as :func:`keep_event_order` got it."""
    if not isinstance(event, dict):
        return event
    if isinstance(message := event.get("message"), dict) and FIELD in message:
        event["message"] = message_in_order(message)
    return _in_order(event, event.keys() & _OF_EVENTS)


def _kept(row: dict[str, Any], fields: Collection[str]) -> dict[str, Any]:
    order: Order = []
    sent = {key: row[key] for key in row if key in fields}
    if FIELD in row or not _note(sent, order):
        return row
    while order and order[-1] == 0:
        order.pop()
    return {**row, FIELD: order} if order else row


def _in_order(row: dict[str, Any], fields: Collection[str]) -> dict[str, Any]:
    if FIELD not in row:
        return row
    order = row.pop(FIELD)
    if not isinstance(order, list):
        return row
    sent = _arranged({key: row[key] for key in fields}, iter(order))
    return {key: row[key] for key in row if key not in fields} | sent


def _note(value: Any, order: Order) -> bool:
    """Add the order of every dict in ``value``; whether all of them can be noted."""
    if isinstance(value, (list, tuple)):
        return all([_note(item, order) for item in value])
    if not isinstance(value, dict):
        return True
    if not all(isinstance(key, str) for key in value):
        return False
    keys = sorted(value)
    places = {key: place for place, key in enumerate(keys)}
    order.append(0 if list(value) == keys else [places[key] for key in value])
    return all([_note(value[key], order) for key in keys])


def _arranged(value: Any, order: Iterator[Any]) -> Any:
    if isinstance(value, list):
        return [_arranged(item, order) for item in value]
    if not isinstance(value, dict):
        return value
    keys = sorted(value)
    places = next(order, 0)
    items = {key: _arranged(value[key], order) for key in keys}
    if not isinstance(places, list) or sorted(places) != list(range(len(keys))):
        return items
    return {keys[place]: items[keys[place]] for place in places}
