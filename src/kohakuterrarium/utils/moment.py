"""Times as KT writes them."""

import math
import time
from datetime import datetime, timedelta, timezone
from typing import Any


def moment(value: Any) -> float | None:
    """An ISO time as seconds since 1970, one without a zone as UTC; ``None`` for no time."""
    try:
        at = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).timestamp()


def by_clock_here(value: Any, ahead: float, *, is_to_come: bool = False) -> Any:
    """A time that a clock ``ahead`` by so many seconds gave, by the clock here.

    It is an ISO time or seconds since 1970, and never later than now unless it
    ``is_to_come``; anything else stays as it is.
    """
    latest = math.inf if is_to_come else time.time()
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return min(value - ahead, latest)
    if not isinstance(value, str) or (at := moment(value)) is None:
        return value
    here = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return (here + timedelta(seconds=min(at - ahead, latest) - at)).isoformat()


__all__ = ["by_clock_here", "moment"]
