"""Times as a user types them: :func:`kohakuterrarium.modules.trigger.when.read_typed`."""

import pytest

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.modules.trigger.scheduler import SchedulerTrigger
from kohakuterrarium.modules.trigger.when import read_typed, typed_form


@pytest.mark.parametrize(
    ("typed", "when", "rest"),
    [
        ("every 30m Read your rules.", {"every_minutes": 30}, "Read your rules."),
        ("every 45 minutes look", {"every_minutes": 45}, "look"),
        ("every 30 mice are fed", {"every_minutes": 30}, "mice are fed"),
        ("Every 2h  look\nand tell", {"every_minutes": 120}, "look\nand tell"),
        ("hourly 15 look", {"hourly_at": 15}, "look"),
        (
            "daily 9:00 on Thursday, mon look",
            {"daily_at": "9:00", "days": ["mon", "thu"]},
            "look",
        ),
        ("when charging: look: now", {"what": "charging"}, "look: now"),
        (
            "When tag my desk between 18:00-6:00 on fri: look",
            {
                "what": "tag",
                "which": "my desk",
                "between": ["18:00", "06:00"],
                "days": ["fri"],
            },
            "look",
        ),
        ("daily 09:00 on your own: look", {"daily_at": "09:00"}, "on your own: look"),
    ],
)
def test_the_time_is_read_and_the_text_is_left(typed, when, rest):
    assert read_typed(typed) == (when, rest)


@pytest.mark.parametrize(
    "typed",
    [
        "",
        "soon",
        "every day look",
        "every 0m look",
        "daily 25:00 look",
        "hourly 60 x",
        "when on fri",
    ],
)
def test_what_is_no_time_is_refused(typed):
    with pytest.raises(ConfigError):
        read_typed(typed)


@pytest.mark.parametrize(
    ("when", "typed"),
    [
        ({"every_minutes": 30}, "every 30m"),
        ({"every_minutes": 120, "days": ["mon", 5]}, "every 2h on mon,5"),
        ({"hourly_at": 0}, "hourly 0"),
        ({"daily_at": "09:00"}, "daily 09:00"),
        ({"interval": 300.0}, "every 5m"),
        ({"what": "tag", "which": "look on"}, 'when tag "look on"'),
        ({"what": "charging", "days": ["fri", 5]}, "when charging on fri,5"),
        ({"interval": 7}, ""),
    ],
)
def test_a_time_is_shown_the_way_it_is_typed(when, typed):
    assert typed_form(when) == typed


def test_a_check_that_comes_back_still_leaves_times_out():
    check = SchedulerTrigger(every_minutes=30, prompt="p", skip_busy=True)
    assert SchedulerTrigger.from_resume_dict(check.to_resume_dict()).skip_busy
    assert "skip_busy" not in SchedulerTrigger(hourly_at=5).to_resume_dict()
