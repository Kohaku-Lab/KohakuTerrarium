"""Rows that tell again what another branch or another creature has recorded."""

from typing import Any

# Set on a row that repeats one of another branch: nothing happened again.
CARRIED = "carried"
# Names, on a row as a bud reads it, the creature that it was recorded for.
INHERITED = "inherited_from"


def is_repeated(event: dict[str, Any]) -> bool:
    """Whether ``event`` repeats what another branch of the same turn holds."""
    return event.get(CARRIED) is True


def is_carried(event: dict[str, Any]) -> bool:
    """Whether ``event`` only tells again what is recorded elsewhere, so that nothing
    counts it."""
    return is_repeated(event) or INHERITED in event


def without_carried(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The events that record something that happened."""
    return [event for event in events if not is_carried(event)]
