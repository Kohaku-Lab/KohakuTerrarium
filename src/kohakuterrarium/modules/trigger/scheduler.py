"""Fire clock-aligned recurring events at minute, hourly, or daily intervals."""

import asyncio
from datetime import datetime, timedelta
from typing import Any

from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.modules.trigger.base import BaseTrigger
from kohakuterrarium.utils.clock import LOOK_AGAIN_S, Clock, follow_time_zone
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_HOUR_S = 3600.0
_DAY_S = 24 * _HOUR_S
_DAY_MINUTES = 24 * 60


class SchedulerTrigger(BaseTrigger):
    """Fire according to one clock-aligned minute, hourly, or daily schedule."""

    resumable = True
    universal = True
    waits_for_turn = True

    setup_tool_name = "add_schedule"
    setup_description = (
        "Install a clock-aligned schedule: fire every N minutes, daily at HH:MM, "
        "or hourly at minute :MM."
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
            "prompt": {
                "type": "string",
                "description": "Prompt injected when the schedule fires.",
            },
        },
        "required": ["prompt"],
    }
    setup_full_doc = (
        "Installs a SchedulerTrigger. Provide exactly one of `every_minutes`, "
        "`daily_at`, or `hourly_at` — they cannot be combined. `every_minutes` "
        "aligns to midnight so e.g. `every_minutes: 30` fires at :00 and :30 "
        "of every hour. Stash the returned trigger id to stop_task later."
    )

    def __init__(
        self,
        every_minutes: int | None = None,
        daily_at: str | None = None,
        hourly_at: int | None = None,
        prompt: str | None = None,
        **options: Any,
    ):
        """Initialize one schedule mode and its emitted prompt."""
        super().__init__(prompt=prompt, **options)
        self.every_minutes = every_minutes
        self.daily_at = daily_at
        self.hourly_at = hourly_at
        self.clock = Clock()
        self._stop_event: asyncio.Event | None = None
        # The time after which the next one counts.
        self._since = 0.0

    def to_resume_dict(self) -> dict[str, Any]:
        return {
            "every_minutes": self.every_minutes,
            "daily_at": self.daily_at,
            "hourly_at": self.hourly_at,
            "prompt": self.prompt,
        }

    @classmethod
    def from_resume_dict(cls, data: dict[str, Any]) -> "SchedulerTrigger":
        return cls(
            every_minutes=data.get("every_minutes"),
            daily_at=data.get("daily_at"),
            hourly_at=data.get("hourly_at"),
            prompt=data.get("prompt"),
        )

    async def _on_start(self) -> None:
        self._stop_event = asyncio.Event()
        logger.debug(
            "Scheduler trigger started",
            every_minutes=self.every_minutes,
            daily_at=self.daily_at,
            hourly_at=self.hourly_at,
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

        now = datetime.fromtimestamp(self.clock.now())
        return self._create_event(
            EventType.TIMER,
            content=self.prompt or f"Scheduled event at {now.strftime('%H:%M')}",
            context={
                "trigger": "scheduler",
                "time": now.isoformat(),
                "every_minutes": self.every_minutes,
                "daily_at": self.daily_at,
                "hourly_at": self.hourly_at,
            },
        )

    def _next_time(self) -> float:
        """The first time of the schedule after the last one, by the clock as it is now."""
        now = self.clock.now()
        # A clock set back brings no time of day twice; shorter schedules follow it, but
        # for the small corrections that every computer makes.
        if self._since - now > (_DAY_S if self.daily_at else 60):
            self._since = now
        since = datetime.fromtimestamp(self._since)

        if self.every_minutes:
            # Minute intervals align to midnight rather than trigger start time.
            slot = (since.hour * 60 + since.minute) // self.every_minutes + 1
            minutes = min(slot * self.every_minutes, _DAY_MINUTES)
            passed = since.hour * 60 + since.minute
            minute = self._since - since.second - since.microsecond / 1e6
            return minute + (minutes - passed) * 60

        if self.daily_at:
            parts = self.daily_at.split(":")
            hour, minute = int(parts[0]), int(parts[1]) if len(parts) > 1 else 0
            day = since.date()
            while True:
                at = datetime(day.year, day.month, day.day, hour, minute).timestamp()
                if at > self._since:
                    return at
                day += timedelta(days=1)

        if self.hourly_at is not None:
            at = since.replace(minute=self.hourly_at, second=0, microsecond=0)
            ahead = at.timestamp() - self._since
            return self._since + (ahead if ahead > 0 else ahead + _HOUR_S)

        return self._since + 60
