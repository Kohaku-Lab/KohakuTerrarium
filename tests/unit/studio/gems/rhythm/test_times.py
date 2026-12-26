"""``studio/gems/rhythm/times.py``."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from kohakuterrarium.studio.gems.rhythm.times import (
    in_window,
    next_by_rule,
    next_clock_time,
    parse_wake,
    say_rule,
    zone_of,
    zone_to_keep,
)

TAIPEI, BERLIN = ZoneInfo("Asia/Taipei"), ZoneInfo("Europe/Berlin")


def moment(text: str, zone=TAIPEI) -> float:
    return datetime.fromisoformat(text).replace(tzinfo=zone).timestamp()


NOW = moment("2027-01-05 10:00")  # a Tuesday


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("in 40m", "2027-01-05 10:40"),
        ("in 1.5 hours", "2027-01-05 11:30"),
        ("IN 3 days", "2027-01-08 10:00"),
        ("2027-02-01 09:00", "2027-02-01 09:00"),
        ("09:00", "2027-01-06 09:00"),
        ("11:00", "2027-01-05 11:00"),
        ("tomorrow  9:05", "2027-01-06 09:05"),
        ("daily 08:30", "2027-01-06 08:30"),
        ("weekdays 10:30", "2027-01-05 10:30"),
        ("weekly mon 08:30", "2027-01-11 08:30"),
        ("weekly tue 10:00", "2027-01-12 10:00"),
        ("weekly fri, wed 08:30", "2027-01-06 08:30"),
        ("monthly 20 5 09:00", "2027-01-20 09:00"),
        ("monthly last 9:00", "2027-01-31 09:00"),
    ],
)
def test_every_form_names_a_time_and_can_be_said_again(text, expected):
    rule = parse_wake(text, NOW, TAIPEI)
    assert next_by_rule(rule, NOW, TAIPEI) == moment(expected)
    assert parse_wake(say_rule(rule, TAIPEI), NOW, TAIPEI) == rule


@pytest.mark.parametrize(
    "text",
    [
        "",
        "soon",
        "25:00",
        "daily",
        "weekly 09:00",
        "daily mon 09:00",
        "weekly 5 09:00",
        "monthly 09:00",
        "monthly mon 09:00",
        "monthly 32 09:00",
        "2027-02-30 09:00",
        "when",
        "when charging between 18:00",
    ],
)
def test_what_is_no_time_is_refused(text):
    with pytest.raises(ValueError):
        parse_wake(text, NOW, TAIPEI)


def test_what_happens_is_a_rule_that_no_time_makes_due():
    rule = parse_wake("when tag Desk between 18:00-6:00 on mon, thu", NOW, TAIPEI)
    assert next_by_rule(rule, NOW, TAIPEI) is None
    assert parse_wake(say_rule(rule, TAIPEI), NOW, TAIPEI) == rule


def test_once_is_used_up_and_weekdays_leave_the_weekend_out():
    assert next_by_rule({"kind": "once", "at": NOW}, NOW, TAIPEI) is None
    friday = moment("2027-01-08 12:00")
    rule = {"kind": "weekdays", "at": "09:00"}
    assert next_by_rule(rule, friday, TAIPEI) == moment("2027-01-11 09:00")


def test_a_day_with_a_changed_clock_has_the_time_once():
    before = moment("2027-03-28 00:30", BERLIN)
    first = next_clock_time("02:30", before, BERLIN)
    second = next_clock_time("02:30", first, BERLIN)
    assert before < first < before + 3 * 3600
    assert second == moment("2027-03-29 02:30", BERLIN)


def test_window_over_midnight():
    assert in_window(moment("2027-01-05 23:00"), "22:00", "08:00", TAIPEI)
    assert in_window(moment("2027-01-05 07:59"), "22:00", "08:00", TAIPEI)
    assert not in_window(moment("2027-01-05 08:00"), "22:00", "08:00", TAIPEI)
    assert not in_window(NOW, "09:00", "09:00", TAIPEI)


def test_unknown_zone_is_that_of_this_computer():
    assert zone_of("") is None and zone_of("Mars/Base") is None
    assert zone_of("Asia/Taipei") == TAIPEI


def test_a_zone_is_kept_where_the_clock_here_shows_something_else():
    zones = ("Pacific/Kiritimati", "Pacific/Niue")
    # No computer has both clocks.
    assert "Pacific/Kiritimati" in [zone_to_keep(name, NOW) for name in zones]
    assert zone_to_keep("Mars/Base", NOW) == zone_to_keep("", NOW) == ""
