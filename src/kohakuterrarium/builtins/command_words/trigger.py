"""What a trigger is called for the user."""

import re

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.utils.language import system_language

# The `type` of a config, the class and the event of what KT brings along.
_KINDS = {
    "timer": "timer",
    "TimerTrigger": "timer",
    "SchedulerTrigger": "schedule",
    "channel": "channel",
    "ChannelTrigger": "channel",
    "context": "context change",
    "context_update": "context change",
    "ContextUpdateTrigger": "context change",
}
# The ids KT makes for a trigger that nobody named.
_BY_TYPE = re.compile(r"(.+)_builtin")
_BY_CLASS = re.compile(r"(?:custom|package)_([A-Z]\w*)")
_BY_CHANCE = re.compile(r"trigger_[0-9a-f]{8}")


def trigger_kind(kind: str, say: Say | None = None) -> str:
    """A kind of trigger in the user's words; one that KT does not know stays."""
    word = _KINDS.get(kind)
    return (say or Say(system_language()))(word) if word else kind


def trigger_name(trigger_id: str, kind: str = "", say: Say | None = None) -> str:
    """The name the user gave a trigger, else what it is.

    ``kind`` is its class or the type of its event. The name is empty when
    neither says anything.
    """
    if made := _BY_TYPE.fullmatch(trigger_id):
        return trigger_kind(made[1], say)
    if made := _BY_CLASS.fullmatch(trigger_id):
        return made[1]
    if _BY_CHANCE.fullmatch(trigger_id):
        return trigger_kind(kind, say)
    return trigger_id


__all__ = ["trigger_kind", "trigger_name"]
