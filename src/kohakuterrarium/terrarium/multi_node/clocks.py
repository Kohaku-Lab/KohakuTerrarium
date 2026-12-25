"""The times that a machine tells, by the clock of the host."""

from typing import Any

from kohakuterrarium.utils.moment import by_clock_here

# Where a node tells a time, as ISO text or in seconds since 1970.
_TIMES = frozenset(
    {"started_at", "ended_at", "asked_at", "created_at", "waits_since", "at"}
)
# Where the time is the next one at which something is done.
_TO_COME = "outage"


def clock_ahead(service: Any, node: str) -> float:
    """Seconds that the clock of a machine is ahead of the one here; 0 for a right one."""
    ahead = getattr(getattr(service, "host", None), "clock_ahead", None)
    return ahead(node) if ahead is not None else 0.0


def times_here(told: Any, ahead: float, *, is_to_come: bool = False) -> Any:
    """``told`` with every time in it by the clock here, that of its machine being
    ``ahead`` by so many seconds."""
    if not ahead:
        return told
    if isinstance(told, list):
        return [times_here(one, ahead, is_to_come=is_to_come) for one in told]
    if not isinstance(told, dict):
        return told
    return {
        key: (
            by_clock_here(one, ahead, is_to_come=is_to_come)
            if key in _TIMES
            else times_here(one, ahead, is_to_come=is_to_come or key == _TO_COME)
        )
        for key, one in told.items()
    }


def goes_on_here(told: dict[str, Any], ahead: float) -> dict[str, Any]:
    """A frame or row of a creature, or a piece of the news of its task, that says when
    it goes on, with that time by the clock here."""
    if not ahead:
        return told
    here = {}
    if told.get("outage"):
        here["outage"] = times_here(told["outage"], ahead, is_to_come=True)
    if told.get("silence"):
        here["silence"] = times_here(told["silence"], ahead)
    for key in ("returns_at", *(("at",) if told.get("news") == "returns" else ())):
        if told.get(key):
            here[key] = by_clock_here(told[key], ahead, is_to_come=True)
    return told | here if here else told


__all__ = ["clock_ahead", "goes_on_here", "times_here"]
