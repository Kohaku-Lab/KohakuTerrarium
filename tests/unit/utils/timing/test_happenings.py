"""``utils/timing/happenings.py``: which happenings a rule means."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from kohakuterrarium.utils.timing.happenings import (
    Happening,
    fits,
    read_rule,
    rule_in,
    say,
)

TAIPEI = ZoneInfo("Asia/Taipei")
NIGHT = {"what": "charging", "between": ["18:00", "06:00"]}


@pytest.mark.parametrize(
    ("rule", "at", "wakes"),
    [
        ({"what": "charging"}, "2027-01-08 12:00", True),
        ({"what": "unplugged"}, "2027-01-08 12:00", False),
        (NIGHT, "2027-01-08 17:59", False),
        (NIGHT, "2027-01-08 18:00", True),
        (NIGHT, "2027-01-09 05:59", True),
        (NIGHT, "2027-01-09 06:00", False),
        # The night of Friday, the 8th, ends on Saturday morning.
        ({**NIGHT, "days": ["fri"]}, "2027-01-09 01:00", True),
        ({**NIGHT, "days": ["fri"]}, "2027-01-08 01:00", False),
        ({"what": "charging", "days": ["fri"]}, "2027-01-09 01:00", False),
        # The same time twice is the whole day.
        ({"what": "charging", "between": ["8:00", "08:00"]}, "2027-01-08 12:00", True),
        # What YAML makes of 18:00 and 23:00 without quotes.
        ({"what": "charging", "between": [1080, 1380]}, "2027-01-08 19:00", True),
    ],
)
def test_a_rule_means_some_hours_of_some_days_by_the_clock_of_the_user(rule, at, wakes):
    moment = datetime.fromisoformat(at).replace(tzinfo=TAIPEI).timestamp()
    happening = Happening("phone", "charging", moment)
    assert fits(read_rule(rule), happening, TAIPEI) == wakes


@pytest.mark.parametrize(
    ("which", "touched", "wakes"),
    [("", "desk", True), ("Desk", "desk", True), ("desk", "door", False)],
)
def test_a_tag_is_known_by_its_name(which, touched, wakes):
    rule = read_rule({"what": "tag", "which": which})
    assert fits(rule, Happening("phone", "tag", 1e9, touched), TAIPEI) == wakes


@pytest.mark.parametrize(
    "words", ["when arrived home", "when left between 18:00-06:00"]
)
def test_a_place_is_typed_and_told_by_its_name(words):
    rule = rule_in(words)
    assert say(rule) == words
    home = Happening("phone", rule["what"], 1e9, "Home")
    assert fits(rule, home, ZoneInfo("UTC"))


@pytest.mark.parametrize(
    "wrong",
    [
        {},
        {"what": "two words"},
        {"what": "charging", "between": ["18:00"]},
        {"what": "charging", "between": ["18:00", "25:00"]},
        {"what": "charging", "days": ["someday"]},
        {"what": "tag", "which": 'a "quoted" name'},
    ],
)
def test_what_is_no_rule_is_refused(wrong):
    with pytest.raises(ValueError):
        read_rule(wrong)
