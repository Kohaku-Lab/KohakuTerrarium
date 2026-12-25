"""Fire at times of the clock: every so many minutes, hourly or daily, on all days or some."""

import asyncio
from datetime import date, datetime, timedelta
from typing import Any

from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.modules.trigger.base import BaseTrigger
from kohakuterrarium.modules.trigger.when import read_when
from kohakuterrarium.utils.days import Day, falls_on, read_days
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.clock import LOOK_AGAIN_S, Clock, follow_time_zone

logger = get_logger(__name__)

_HOUR_S = 3600.0
_DAY_S = 24 * _HOUR_S
_DAY_MINUTES = 24 * 60


class SchedulerTrigger(BaseTrigger):
    """Fire at the one time it has: a minute interval, a minute of the hour or a time of day.

    With ``days`` only on those, see :mod:`kohakuterrarium.utils.days`.
    """

    resumable = True
    universal = True
    waits_for_turn = True

    setup_tool_name = "add_schedule"
    setup_description = (
        "Wake yourself by the clock: daily, hourly or every N minutes, on all or "
        "certain days. Use it for a time of day. Not for a pause in seconds - use "
        "add_timer."
    )
    setup_param_schema = {
        "type": "object",
        "properties": {
            "every_minutes": {
                "type": "integer",
                "description": "Fire every N minutes, aligned to midnight (1-1440).",
            },
            "daily_at": {
                "type": "string",
                "description": "Fire daily at HH:MM (24h clock).",
            },
            "hourly_at": {
                "type": "integer",
                "description": "Fire every hour at minute :MM (0-59).",
            },
            "days": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Only on these days: mon to sun, 1 to 31 (day of the month), last. "
                    "Omit for every day."
                ),
            },
            "prompt": {
                "type": "string",
                "description": "What you are told each time",
            },
        },
        "required": ["prompt"],
    }
    setup_full_doc = (
        "Give exactly one of `every_minutes`, `daily_at` and `hourly_at`; "
        "`every_minutes: 30` is :00 and :30 of every hour. `days` goes with each of "
        "them: `[mon, thu]`, or `[5, last]` for the 5th and the last day of every "
        "month; a day that a month does not have is its last day. You get a message "
        "`[Trigger <id> fired]` with your `prompt` each time, until `delete_trigger` "
        "ends it."
    )

    def __init__(
        self,
        every_minutes: int | None = None,
        daily_at: str | None = None,
        hourly_at: int | None = None,
        prompt: str | None = None,
        days: list[Day] | str | None = None,
        skip_busy: bool = False,
        **options: Any,
    ):
        """Initialize one schedule mode and its emitted prompt.

        With ``skip_busy`` a time that comes while a turn runs is left out.
        """
        super().__init__(prompt=prompt, **options)
        self.every_minutes = every_minutes
        self.daily_at = daily_at
        self.hourly_at = hourly_at
        self.days = read_days(days) if days else None
        self.skip_busy = skip_busy
        self.clock = Clock()
        self._stop_event: asyncio.Event | None = None
        # The time after which the next one counts.
        self._since = 0.0

    def to_resume_dict(self) -> dict[str, Any]:
        return {
            "every_minutes": self.every_minutes,
            "daily_at": self.daily_at,
            "hourly_at": self.hourly_at,
            "days": self.days,
            "prompt": self.prompt,
            **({"skip_busy": True} if self.skip_busy else {}),
        }

    @classmethod
    def from_resume_dict(cls, data: dict[str, Any]) -> "SchedulerTrigger":
        return cls(
            every_minutes=data.get("every_minutes"),
            daily_at=data.get("daily_at"),
            hourly_at=data.get("hourly_at"),
            prompt=data.get("prompt"),
            days=data.get("days"),
            skip_busy=bool(data.get("skip_busy")),
        )

    @classmethod
    def from_setup_args(cls, args: dict[str, Any]) -> "SchedulerTrigger":
        return cls(prompt=args.get("prompt"), **read_when(args))

    async def _on_start(self) -> None:
        self._stop_event = asyncio.Event()
        logger.debug(
            "Scheduler trigger started",
            every_minutes=self.every_minutes,
            daily_at=self.daily_at,
            hourly_at=self.hourly_at,
            days=self.days,
        )

    async def _on_stop(self) -> None:
        if self._stop_event:
            self._stop_event.set()

    async def wait_for_trigger(self) -> TriggerEvent | None:
        if not self._running or not self._stop_event:
            return None
        self._since = max(self._since, self.clock.now())
        while (left := self._next_time() - self.clock.now()) > 0:
            await self.clock.wait(min(left, LOOK_AGAIN_S), self._stop_event)
            if self._stop_event.is_set():
                return None
            follow_time_zone()
        if self._stop_event.is_set():
            return None

        return self.event_at(self.clock.now())

    def event_at(self, at: float) -> TriggerEvent:
        now = datetime.fromtimestamp(at)
        return self._create_event(
            EventType.TIMER,
            content=self.prompt or f"Scheduled event at {now.strftime('%H:%M')}",
            context={
                "trigger": "scheduler",
                "time": now.isoformat(),
                "every_minutes": self.every_minutes,
                "daily_at": self.daily_at,
                "hourly_at": self.hourly_at,
                "days": self.days,
            },
        )

    def _next_time(self) -> float:
        """The first time of the schedule after the last one, by the clock as it is now."""
        now = self.clock.now()
        # A clock set back brings no time of day twice; shorter schedules follow it, but
        # for the small corrections that every computer makes.
        if self._since - now > (_DAY_S if self.daily_at else 60):
            self._since = now
        return self._first_after(self._since)

    def next_at(self) -> float | None:
        return self._first_after(max(self._since, self.clock.now()))

    def _first_after(self, moment: float) -> float:
        """The first time of the schedule after ``moment``, on one of its days."""
        at = self._time_after(moment)
        while self.days and not falls_on(day := _day_of(at), self.days):
            while not falls_on(day, self.days):
                day += timedelta(days=1)
            midnight = datetime(day.year, day.month, day.day).timestamp()
            at = self._time_after(midnight - 1)
        return at

    def _time_after(self, moment: float) -> float:
        """The first time of the schedule after ``moment``, whatever the day."""
        since = datetime.fromtimestamp(moment)

        if self.every_minutes:
            # Minute intervals align to midnight rather than trigger start time.
            slot = (since.hour * 60 + since.minute) // self.every_minutes + 1
            minutes = min(slot * self.every_minutes, _DAY_MINUTES)
            passed = since.hour * 60 + since.minute
            minute = round(moment - since.second - since.microsecond / 1e6)
            return minute + (minutes - passed) * 60

        if self.daily_at:
            parts = self.daily_at.split(":")
            hour, minute = int(parts[0]), int(parts[1]) if len(parts) > 1 else 0
            day = since.date()
            while True:
                at = datetime(day.year, day.month, day.day, hour, minute).timestamp()
                if at > moment:
                    return at
                day += timedelta(days=1)

        if self.hourly_at is not None:
            at = since.replace(minute=self.hourly_at, second=0, microsecond=0)
            ahead = at.timestamp() - moment
            return round(moment + (ahead if ahead > 0 else ahead + _HOUR_S))

        return moment + 60


def _day_of(moment: float) -> date:
    return datetime.fromtimestamp(moment).date()
