"""Times in a conversation: when it goes on after a pause or on another day, and how long a
turn took. Mixed into ``CreatureView``, whose ``render`` dispatches here; nothing else in the
conversation says a time.
"""

import time
from datetime import datetime
from typing import Any

from kohakutui.ui import Cell, Text

from kohakuterrarium.terminal.ktui.format import duration
from kohakuterrarium.terminal.ktui.words import say

# a message after a longer pause says when it came
PAUSE_SECONDS = 15 * 60
# a turn that took longer says so at its end
LONG_TURN_SECONDS = 30
# what is drawn when a message comes, and what shows that the conversation goes on
MESSAGES = {"user_message", "inbound"}
GOES_ON = {
    "text",
    "tool_start",
    "tool_end",
    "tool_runs",
    "subagent_start",
    "subagent_end",
    "subagent_runs",
}


class TimeLines:
    processing: bool

    def _init_times(self) -> None:
        # when something was last said or done
        self._last_at: float | None = None
        # the time of what is drawn from the history; None: it happens now
        self._drawn_at: float | None = None
        # when the running turn began
        self._turn_at: float | None = None

    @property
    def turn_open(self) -> bool:
        """Whether a turn began that has not ended here."""
        return self._turn_at is not None

    def turn_starts(self) -> None:
        self._turn_at = self._turn_at or time.time()

    def turn_ends(self) -> None:
        """Says how long the turn took."""
        began, self._turn_at = self._turn_at, None
        self._last_at = time.time()
        if began is not None:
            self.render("turn_took", time.time() - began)

    def _turn_since(self, began: float | None) -> None:
        """The history knows when the running turn began (None: no turn runs)."""
        self._turn_at = began

    def _at(self, last: float | None, now: float | None) -> None:
        """What follows was recorded at ``now``, after a last event at ``last``; ``now`` is
        None when it happens as it is drawn."""
        self._last_at, self._drawn_at = last, now

    def _tell_time(self, method: str, args: tuple) -> None:
        """Before ``method`` is drawn: the time, when it is a message after a pause or the
        first one of a day."""
        now = self._drawn_at or time.time()
        if method not in MESSAGES:
            if method in GOES_ON:
                self._last_at = now
            return
        if method == "user_message" and args[0].startswith(("/", "!")):
            return
        last, self._last_at = self._last_at, now
        at = datetime.fromtimestamp(now)
        if last is None or datetime.fromtimestamp(last).date() != at.date():
            self._time_line(f"{at:%Y-%m-%d %H:%M}")
        elif now - last > PAUSE_SECONDS:
            self._time_line(f"{at:%H:%M}")

    def _turn_took(self, seconds: float) -> None:
        if seconds > LONG_TURN_SECONDS:
            self._time_line(say("took {time}", time=duration(seconds)))

    def _time_line(self, text: str) -> None:
        self._assistant_end()
        spec: Any = Cell(role="system", icon=" ", children=[Text(text, tone="faint")])
        self._seal(spec)


__all__ = ["TimeLines"]
