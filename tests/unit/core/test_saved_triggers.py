"""Triggers of older sessions are found again.

A session keeps a trigger by the module and the name of its class; one that is not found
is left out, so its creature never wakes again.
"""

import pytest

from kohakuterrarium.core.loader import ModuleLoader


@pytest.mark.parametrize(
    ("module", "name", "data"),
    [
        (
            "kohakuterrarium.modules.trigger.channel",
            "ChannelTrigger",
            {"channel_name": "news", "subscriber_id": "ann", "prompt": "read"},
        ),
        (
            "kohakuterrarium.modules.trigger.scheduler",
            "SchedulerTrigger",
            {"every_minutes": 30, "daily_at": None, "hourly_at": None, "prompt": "go"},
        ),
        (
            "kohakuterrarium.modules.trigger.timer",
            "TimerTrigger",
            {"interval": 60, "prompt": "look", "immediate": False},
        ),
    ],
)
def test_a_trigger_saved_by_2_x_is_made_again(module, name, data):
    trigger = ModuleLoader().load_class(module, name, "package").from_resume_dict(data)
    assert data.items() <= trigger.to_resume_dict().items()
