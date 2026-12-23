"""Rows that a new branch of a turn repeats from an earlier one."""

from typing import Any

# Set on a row that repeats one of another branch: nothing happened again.
CARRIED = "carried"


def is_carried(event: dict[str, Any]) -> bool:
    """Whether ``event`` only repeats what a branch keeps, so nothing counts it."""
    return event.get(CARRIED) is True


def without_carried(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The events that record something that happened."""
    return [event for event in events if not is_carried(event)]
