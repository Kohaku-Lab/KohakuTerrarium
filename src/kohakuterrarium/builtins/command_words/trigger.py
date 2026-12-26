"""What a trigger is called for the user, and when it wakes the creature."""

import re
from datetime import date, datetime
from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.utils.wording.language import system_language

# The `type` of a config, the class and the event of what KT brings along.
_KINDS = {
    "timer": "timer",
    "TimerTrigger": "timer",
    "schedule": "schedule",
    "SchedulerTrigger": "schedule",
    "happening": "happening",
    "HappeningTrigger": "happening",
    "channel": "channel",
    "ChannelTrigger": "channel",
    "context": "context change",
    "context_update": "context change",
    "ContextUpdateTrigger": "context change",
}
# The ids KT makes for a trigger that nobody named, numbered from the second on.
_BY_TYPE = re.compile(r"(.+)_builtin(_\d+)?")
_BY_CLASS = re.compile(r"(?:custom|package)_([A-Z]\w*?)(_\d+)?")
_BY_CHANCE = re.compile(r"trigger_[0-9a-f]{8}")


def trigger_kind(kind: str, say: Say | None = None) -> str:
    """A kind of trigger in the user's words; one that KT does not know stays."""
    word = _KINDS.get(kind)
    return (say or Say(system_language()))(word) if word else kind


def _number(made: re.Match) -> str:
    return (made[2] or "").replace("_", " ")


def trigger_name(trigger_id: str, kind: str = "", say: Say | None = None) -> str:
    """The name the user gave a trigger, else what it is.

    ``kind`` is its class or the type of its event. The name is empty when
    neither says anything.
    """
    if made := _BY_TYPE.fullmatch(trigger_id):
        return trigger_kind(made[1], say) + _number(made)
    if made := _BY_CLASS.fullmatch(trigger_id):
        return made[1] + _number(made)
    if _BY_CHANCE.fullmatch(trigger_id):
        return trigger_kind(kind, say)
    return trigger_id


def time_text(time: dict[str, Any], say: Say | None = None) -> str:
    """When a trigger with a clock or a happening fires, in the user's words."""
    say = say or Say(system_language())
    minutes = time.get("every_minutes")
    if time.get("what"):
        said = _happening_text(time, say)
    elif time.get("daily_at"):
        said = say("every day at {time}", time=time["daily_at"])
    elif time.get("hourly_at") is not None:
        said = say("every hour at minute {n}", n=time["hourly_at"])
    elif minutes is None:
        said = say.many(time["interval"], "every second", "every {n:g} seconds")
    elif minutes % 60:
        said = say.many(minutes, "every minute", "every {n} minutes")
    else:
        said = say.many(minutes // 60, "every hour", "every {n} hours")
    days = ", ".join(map(str, time.get("days") or ()))
    return say("{when}, only on {days}", when=said, days=days) if days else said


def _happening_text(rule: dict[str, Any], say: Say) -> str:
    match rule["what"]:
        case "charging":
            said = say("when a phone begins to charge")
        case "unplugged":
            said = say("when a phone is unplugged")
        case "tag" if rule.get("which"):
            said = say("when the tag “{name}” is touched", name=rule["which"])
        case "tag":
            said = say("when any tag is touched")
        case "arrived" if rule.get("which"):
            said = say("when a phone arrives at “{name}”", name=rule["which"])
        case "arrived":
            said = say("when a phone arrives at a place")
        case "left" if rule.get("which"):
            said = say("when a phone leaves “{name}”", name=rule["which"])
        case "left":
            said = say("when a phone leaves a place")
        case what:
            said = say("when {what} happens", what=what)
    if between := rule.get("between"):
        start, end = between
        said = say("{when}, between {start} and {end}", when=said, start=start, end=end)
    return said


def next_text(at: float | None, say: Say | None = None) -> str:
    """When it fires next, with the date when that is not today; empty without a time."""
    if at is None:
        return ""
    moment = datetime.fromtimestamp(at)
    clock = (
        f"{moment:%H:%M}" if moment.date() == date.today() else f"{moment:%m-%d %H:%M}"
    )
    return (say or Say(system_language()))("next {when}", when=clock)


__all__ = ["next_text", "time_text", "trigger_kind", "trigger_name"]
