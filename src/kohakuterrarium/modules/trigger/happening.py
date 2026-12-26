"""Fire when something happens outside KT, such as a phone that begins to charge."""

import asyncio
from typing import Any

from kohakuterrarium.core.config.check.creature import TRIGGERS_WITH_NEEDS
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.modules.trigger.base import BaseTrigger
from kohakuterrarium.utils.timing.happenings import Happening, fits, read_rule


def read_happening(options: dict[str, Any]) -> dict[str, Any]:
    """The rule of a ``type: happening`` trigger; else a ConfigError."""
    try:
        return read_rule(options)
    except ValueError as exc:
        example = TRIGGERS_WITH_NEEDS["happening"][1]
        raise ConfigError(
            f"A trigger of the type happening: {exc}; write for example `{example}`"
        ) from exc


class HappeningTrigger(BaseTrigger):
    """Fire for each happening that its rule means, see :mod:`kohakuterrarium.utils.timing.happenings`."""

    resumable = True
    universal = True

    setup_tool_name = "add_happening"
    setup_description = (
        "Wake yourself when something happens on a device of the user, such as a phone "
        "that begins to charge. Not for a time of day - use add_schedule."
    )
    setup_param_schema = {
        "type": "object",
        "properties": {
            "what": {
                "type": "string",
                "description": (
                    "charging, unplugged, tag (an NFC tag is touched), arrived or left "
                    "(a place the user named in the KT app)."
                ),
            },
            "which": {
                "type": "string",
                "description": "Only this one: the name of the tag or of the place.",
            },
            "between": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Only from one time to another: ['18:00', '06:00'].",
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
        "required": ["what", "prompt"],
    }
    setup_full_doc = (
        "The KT app on an Android phone or tablet of the user tells KT about it. You get "
        "a message `[Trigger <id> fired: <what happened>]` with your `prompt` each time, "
        "until `delete_trigger` ends it. A phone is charged more than once a day: give "
        "`between` for one of those times. The hours after midnight belong to the day "
        "before, so `days: [fri]` with `['18:00', '06:00']` ends on Saturday morning."
    )

    def __init__(
        self,
        what: str,
        which: str = "",
        between: list[str] | None = None,
        days: list[int | str] | None = None,
        prompt: str | None = None,
        **options: Any,
    ):
        """Initialize the rule and the prompt it is answered with."""
        super().__init__(prompt=prompt, **options)
        self.rule = read_happening(
            {"what": what, "which": which, "between": between, "days": days}
        )
        self._heard: asyncio.Queue[Happening | None] = asyncio.Queue()

    def to_resume_dict(self) -> dict[str, Any]:
        return {**self.rule, "prompt": self.prompt}

    def hear(self, happening: Happening) -> bool:
        """Take in what happened; whether it wakes the creature."""
        if not self._running or not fits(self.rule, happening, None):
            return False
        self._heard.put_nowait(happening)
        return True

    async def _on_stop(self) -> None:
        self._heard.put_nowait(None)

    async def wait_for_trigger(self) -> TriggerEvent | None:
        if not self._running:
            return None
        happening = await self._heard.get()
        return None if happening is None else self._event_of(happening)

    def event_at(self, at: float) -> TriggerEvent:
        """What it sends when that happens at ``at``."""
        rule = self.rule
        return self._event_of(
            Happening("a trial", rule["what"], at, rule.get("which", ""))
        )

    def _event_of(self, happening: Happening) -> TriggerEvent:
        said = happening.said()
        return self._create_event(
            EventType.HAPPENING,
            content=self.prompt or f"It happened: {said}",
            context={
                "trigger": "happening",
                "fired_by": said,
                "source": happening.source,
                "what": happening.what,
                "which": happening.which,
                "at": happening.at,
            },
        )


__all__ = ["HappeningTrigger", "read_happening"]
