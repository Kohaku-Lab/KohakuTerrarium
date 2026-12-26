"""Events for a session that somebody else writes to.

The number of an event is counted in memory by the one who holds the writer lock. Whoever
does not hold it leaves the event as a row with a name of its own, and the holder appends it.
"""

import time
import uuid
from collections.abc import Callable
from typing import Any

from kohakuterrarium.session.vault.io import key_text, scan_keys
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# ``left_event:<when>:<id>``: an event of somebody who may not append it.
LEFT_PREFIX = "left_event:"


class LeftEventsMixin:
    """Leave events for the holder of the writer lock, and append those that were left."""

    state: Any
    holds_writer_lock: bool
    append_event: Callable[..., tuple[str, int]]
    as_one: Callable[[], Any]
    flush: Callable[[], None]

    def leave_event(self, agent: str, event_type: str, data: dict) -> None:
        """Have whoever holds the writer lock append this event, now or later."""
        now = time.time()
        row = {"agent": agent, "type": event_type, "data": {"ts": now, **data}}
        self.state[f"{LEFT_PREFIX}{now:017.6f}:{uuid.uuid4().hex}"] = row
        self.flush()

    def take_left_events(self) -> int:
        """Append what others have left, the oldest first. Returns the count.

        Without the writer lock nothing happens.
        """
        if not self.holds_writer_lock:
            return 0
        keys = sorted(map(key_text, scan_keys(self.state, LEFT_PREFIX)))
        if not keys:
            return 0
        with self.as_one():
            for key in keys:
                try:
                    row = self.state[key]
                    self.append_event(row["agent"], row["type"], dict(row["data"]))
                except Exception as error:
                    logger.warning("Left event dropped", key=key, error=str(error))
                self.state.delete(key)
        return len(keys)


__all__ = ["LEFT_PREFIX", "LeftEventsMixin"]
