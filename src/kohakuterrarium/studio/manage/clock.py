"""The clock by which a manager is told times: that of its user."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, tzinfo

_ZONE: ContextVar[tzinfo | None] = ContextVar("manage_zone", default=None)


@contextmanager
def clock_of(zone: tzinfo | None) -> Iterator[None]:
    """Tell times in ``zone`` inside of this block; ``None`` is this computer's."""
    token = _ZONE.set(zone)
    try:
        yield
    finally:
        _ZONE.reset(token)


def minute(at: float | str) -> str:
    """Seconds since 1970 or an ISO time, to the minute."""
    if isinstance(at, str):
        try:
            moment = datetime.fromisoformat(at)
        except ValueError:
            return at[:16]
    else:
        moment = datetime.fromtimestamp(at).astimezone()
    return moment.astimezone(_ZONE.get()).strftime("%Y-%m-%d %H:%M")


def next_at(at: float | None) -> str:
    """``, next <time>`` behind what wakes a creature; empty where no clock does."""
    return "" if at is None else f", next {minute(at)}"


__all__ = ["clock_of", "minute", "next_at"]
