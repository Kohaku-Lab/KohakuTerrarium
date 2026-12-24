"""Unit tests for :mod:`kohakuterrarium.core.environment`."""

from kohakuterrarium.core.environment import Environment
from kohakuterrarium.core.channel import ChannelRegistry


class TestSessions:

    def test_get_session_returns_same_instance_on_repeat(self):
        e = Environment()
        first = e.get_session("alice")
        second = e.get_session("alice")
        assert first is second


class TestIsolation:
    def test_two_environments_dont_share_sessions(self):
        a = Environment()
        b = Environment()
        a.get_session("alice")
        assert b.list_sessions() == []

    def test_two_environments_dont_share_context(self):
        a = Environment()
        b = Environment()
        a.register("k", "value-a")
        assert b.get("k") is None


class TestEnvironmentInit:

    def test_shared_channels_is_per_instance_registry(self):
        a = Environment()
        b = Environment()
        assert isinstance(a.shared_channels, ChannelRegistry)
        # Two envs MUST NOT share the same registry object.
        assert a.shared_channels is not b.shared_channels
