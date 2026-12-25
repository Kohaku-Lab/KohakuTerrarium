"""When channel messages are read, as settings say it over each other."""

import pytest

from kohakuterrarium.core.config.attention import (
    AttentionRule,
    changed_block,
    channel_block,
    members_called,
    newer_block,
    rule_block,
    said_of,
    without_time,
)
from kohakuterrarium.errors import ConfigError


@pytest.mark.parametrize(
    "raw",
    [
        "often",
        ["named"],
        {"mode": "always"},
        {"quiet": 5},
        {"quiet_seconds": -1},
        {"quiet_seconds": float("inf")},
        {"quiet_seconds": True},
        {"messages": 0},
        {"messages": 2.5},
        {"active_turns": -1},
    ],
)
def test_a_value_that_means_nothing_is_refused(raw):
    with pytest.raises(ConfigError, match="attention"):
        rule_block(raw)


def test_a_rule_keeps_what_the_nearer_one_leaves_out():
    rule = AttentionRule().with_block({"messages": 4}).with_block(rule_block("named"))
    assert (rule.mode, rule.messages, rule.quiet_seconds) == ("named", 4, 60)
    assert rule.with_block({"members": {"ann": {}}, "changed_at": 3.0}) == rule


def test_a_change_touches_only_what_it_names():
    first = changed_block(None, {"messages": 4, "members": {"ann": "named"}}, 1.0)
    more = {"quiet_seconds": 5, "members": {"ann": {"messages": 2}, "bob": "everyone"}}
    second = changed_block(first, more, 2.0)
    ann = {"mode": "named", "messages": 2}
    assert without_time(second) == {
        "messages": 4,
        "quiet_seconds": 5,
        "members": {"ann": ann, "bob": {"mode": "everyone"}},
    }
    # None goes back to what holds without it.
    back = {"messages": None, "members": {"ann": {"mode": None}, "bob": None}}
    third = changed_block(second, back, 3.0)
    assert without_time(third) == {
        "quiet_seconds": 5,
        "members": {"ann": {"messages": 2}},
    }
    assert newer_block(third, second) is third and newer_block(None, first) is first
    # Nothing left is news as well: a machine that still has the old rule takes it.
    gone = changed_block(third, {"quiet_seconds": None, "members": {"ann": None}}, 4.0)
    assert without_time(gone) == {} and newer_block(third, gone) is gone


def test_a_member_is_found_by_each_of_its_names_and_saved_by_the_one_it_has():
    block = channel_block({"members": {"old": "named"}})
    assert said_of(block, ("id", "ann", "old")) == {"mode": "named"}
    assert said_of(block, ("bob",)) == {}
    assert members_called(block, {"old": "ann"}) == {
        "members": {"ann": {"mode": "named"}}
    }
