"""Unit tests for :mod:`kohakuterrarium.terrarium.root`."""

from kohakuterrarium.terrarium import root as root_mod
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


async def test_a_root_takes_the_channels_that_are_there():
    t = await (
        TestTerrariumBuilder()
        .with_creature("alice")
        .with_creature("bob")
        .with_channel("status")
        .with_connection("bob", "alice", channel="chat")
        .build()
    )
    try:
        alice, bob = t.get_creature("alice"), t.get_creature("bob")
        out = await root_mod.assign_root_to(t, alice, report_channel="status")
        assert alice.is_privileged
        assert (out.channels_created, out.channels_listened) == ([], ["status"])
        assert out.report_channel == "status"
        assert set(alice.listen_channels) == {"chat", "status"}
        assert set(bob.send_channels) == {"chat", "status"}
        # One that is not there yet is made.
        out = await root_mod.assign_root_to(t, alice, report_channel="news")
        assert out.channels_created == ["news"]
        assert "news" in alice.listen_channels and "news" in bob.send_channels
    finally:
        await t.shutdown()
