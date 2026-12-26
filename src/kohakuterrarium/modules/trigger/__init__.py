"""Export autonomous trigger protocols and built-in trigger implementations."""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "BaseTrigger": "kohakuterrarium.modules.trigger.base",
    "TriggerModule": "kohakuterrarium.modules.trigger.base",
    "ChannelTrigger": "kohakuterrarium.modules.trigger.channel",
    "ContextUpdateTrigger": "kohakuterrarium.modules.trigger.context",
    "HappeningTrigger": "kohakuterrarium.modules.trigger.happening",
    "SchedulerTrigger": "kohakuterrarium.modules.trigger.scheduler",
    "TimerTrigger": "kohakuterrarium.modules.trigger.timer",
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
