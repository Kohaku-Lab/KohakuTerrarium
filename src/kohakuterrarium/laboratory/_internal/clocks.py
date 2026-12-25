"""How far the clock of another machine is from the one here."""

import time
from collections import deque

# A smaller difference counts as none: it can come from the way of a message.
COUNTS_FROM_SECONDS = 2.0
# Of so many of its messages the quickest one tells the difference.
_SAMPLES = 5


class ClockOf:
    """Measures the clock of a machine by the times that it says.

    A message takes a while, in which the clock seems to be further behind than it is.
    """

    def __init__(self) -> None:
        self._ahead: deque[float] = deque(maxlen=_SAMPLES)

    def said(self, now: float | None) -> None:
        """A message that came now said this time; None when it said none."""
        if now is not None:
            self._ahead.append(now - time.time())

    @property
    def ahead(self) -> float:
        """Seconds that the clock is ahead, negative when it is behind."""
        ahead = max(self._ahead, default=0.0)
        return ahead if abs(ahead) >= COUNTS_FROM_SECONDS else 0.0


__all__ = ["COUNTS_FROM_SECONDS", "ClockOf"]
