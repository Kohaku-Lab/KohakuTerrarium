"""Fire autonomous events at fixed elapsed-time intervals."""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.modules.trigger.base import BaseTrigger
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.clock import Clock

logger = get_logger(__name__)

# One whose time came while nothing ran fires so long after the start.
OVERDUE_SECONDS = 5.0


class TimerTrigger(BaseTrigger):
    """Fire after each interval, optionally once immediately after start."""

    resumable = True
    universal = True
    waits_for_turn = True

    setup_tool_name = "add_timer"
    setup_description = (
        "Wake yourself every N seconds with a prompt of yours. Use it to look at "
        "something again and again. Not for a time of day - use add_schedule."
    )
    setup_param_schema = {
        "type": "object",
        "properties": {
            "interval": {
                "type": "number",
                "description": "Seconds between two times, above 0",
            },
            "prompt": {
                "type": "string",
                "description": "What you are told each time",
            },
            "immediate": {
                "type": "boolean",
                "description": "Also at once (default false)",
                "default": False,
            },
        },
        "required": ["interval", "prompt"],
    }
    setup_full_doc = (
        "You get a message `[Trigger <id> fired]` with your `prompt` every `interval` "
        "seconds, also when nobody writes to you, until `delete_trigger` ends it."
    )

    def to_resume_dict(self) -> dict[str, Any]:
        return {
            "interval": self.interval,
            "prompt": self.prompt,
            "immediate": False,
        }

    @classmethod
    def from_resume_dict(cls, data: dict[str, Any]) -> "TimerTrigger":
        return cls(
            interval=data.get("interval", 60.0),
            prompt=data.get("prompt"),
            immediate=data.get("immediate", False),
        )

    def __init__(
        self,
        interval: float = 60.0,
        prompt: str | None = None,
        immediate: bool = False,
        **options: Any,
    ):
        """Initialize interval, prompt, and immediate-first-fire behavior."""
        super().__init__(prompt=prompt, **options)
        self.interval = interval
        self.immediate = immediate
        self.clock = Clock()
        self._first_trigger = True
        self._stop_event: asyncio.Event | None = None
        # When it is due, and whether that is the end of an interval of a run before.
        self._ends: float | None = None
        self._goes_on = False
        # Called when ``ends`` is another time.
        self.on_interval: Callable[[], None] | None = None

    @property
    def ends(self) -> float | None:
        """When it is due next, as a time of day; past until the turn it asks for begins."""
        return self._ends

    def _is_due_at(self, at: float) -> None:
        self._ends = at
        if self.on_interval is not None:
            self.on_interval()

    def heard(self) -> None:
        """Its turn has begun: it is due again after its interval, which begins anew when
        that turn is over."""
        self._is_due_at(self.clock.now() + self.interval)

    def go_on(self, ends: float) -> None:
        """Begin with the rest of an interval that ``ends`` then; before the start."""
        now = self.clock.now()
        self._ends = min(max(ends, now + OVERDUE_SECONDS), now + self.interval)
        self._goes_on = True

    def next_at(self) -> float | None:
        now = self.clock.now()
        if self.immediate and self._first_trigger and not self._goes_on:
            return now
        return max(now, self._ends) if self._ends else now + self.interval

    def _ensure_events(self) -> None:
        """Lazily create asyncio primitives if not yet initialized."""
        if self._stop_event is None:
            self._stop_event = asyncio.Event()

    async def _on_start(self) -> None:
        """Reset state on start."""
        self._first_trigger = True
        self._ensure_events()
        self._stop_event.clear()
        logger.debug("Timer trigger started", interval=self.interval)

    async def _on_stop(self) -> None:
        """Signal stop."""
        self._ensure_events()
        self._stop_event.set()
        logger.debug("Timer trigger stopped")

    async def wait_for_trigger(self) -> TriggerEvent | None:
        """Wait for timer interval."""
        if not self._running:
            return None

        goes_on, self._goes_on = self._goes_on, False
        if self.immediate and self._first_trigger and not goes_on:
            self._first_trigger = False
            self._is_due_at(self.clock.now())
            return self._create_event(
                EventType.TIMER,
                content=self.prompt or "Timer fired (immediate)",
                context={"trigger": "timer", "interval": self.interval},
            )

        self._first_trigger = False

        self._ensure_events()
        left = self.interval
        if goes_on:
            left = min(left, max(0.0, self._ends - self.clock.now()))
        self._is_due_at(self.clock.now() + left)
        await self.clock.wait(left, self._stop_event)
        if self._stop_event.is_set() or not self._running:
            return None
        return self.event_at(self.clock.now())

    def event_at(self, at: float) -> TriggerEvent:
        return self._create_event(
            EventType.TIMER,
            content=self.prompt or f"Timer fired (interval={self.interval}s)",
            context={"trigger": "timer", "interval": self.interval},
        )
