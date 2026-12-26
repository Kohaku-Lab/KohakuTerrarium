"""What a trigger is called in a terminal: never by an id that KT made up."""

import pytest

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.command_words.trigger import trigger_name


@pytest.mark.parametrize(
    ("trigger_id", "kind", "name"),
    [
        ("timer_builtin", "", "計時器"),
        ("timer_builtin", "TimerTrigger", "計時器"),
        ("context_builtin", "context_update", Say("zh-TW")("context change")),
        ("timer_builtin_2", "", "計時器 2"),
        ("custom_RainTrigger_12", "", "RainTrigger 12"),
        ("rain_builtin", "", "rain"),
        ("custom_RainTrigger", "", "RainTrigger"),
        ("trigger_3fa9c1de", "timer", "計時器"),
        ("trigger_3fa9c1de", "SchedulerTrigger", "排程"),
        ("trigger_3fa9c1de", "HappeningTrigger", Say("zh-TW")("happening")),
        ("trigger_3fa9c1de", "", ""),
        # The names of a user, also those that look like KT's.
        ("timer", "timer", "timer"),
        ("custom_feed", "", "custom_feed"),
        ("每天早上", "timer", "每天早上"),
    ],
)
def test_a_trigger_has_the_name_of_the_user_or_says_what_it_is(trigger_id, kind, name):
    assert trigger_name(trigger_id, kind, Say("zh-TW")) == name
