"""Event types under the names they are recorded by now."""

from typing import Any

FORMER_TYPES = {"note_changed": "memory_changed", "note_seen": "memory_seen"}


def current_type(event_type: Any) -> Any:
    """The present name of a stored event type."""
    if isinstance(event_type, str):
        return FORMER_TYPES.get(event_type, event_type)
    return event_type


def with_current_types(events: list[Any]) -> list[Any]:
    """``events`` just read from a file, each under the present name of its type."""
    for event in events:
        if isinstance(event, dict) and "type" in event:
            event["type"] = current_type(event["type"])
    return events
