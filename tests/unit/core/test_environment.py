"""Unit tests for :mod:`kohakuterrarium.core.environment`."""

from kohakuterrarium.core.environment import Environment


def test_two_creatures_with_one_key_do_not_share_or_drop_each_others_session():
    env = Environment()
    first = env.fresh_session("alice")
    second = env.fresh_session("alice")
    assert first is not second
    env.remove_session("alice", second)
    assert env.get_session("alice") is first
    env.remove_session("alice", first)
    assert env.list_sessions() == []
