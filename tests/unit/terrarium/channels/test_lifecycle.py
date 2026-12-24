"""Unit tests for :mod:`kohakuterrarium.terrarium.channels.lifecycle`.

Most flows are exercised end-to-end through the engine via
``TestTerrariumBuilder``, which gives full coverage of
``disconnect_creatures``, ``remove_channel_from_graph``, and
``apply_split_bookkeeping``."""

import pytest

from kohakuterrarium.terrarium.channels import lifecycle as cl
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder

# ── disconnect_creatures ──────────────────────────────────────


class TestDisconnectCreatures:
    async def test_different_graphs_returns_nothing(self):
        # Two creatures in separate graphs (no connection) → disconnect
        # is a no-op.
        t = await (
            TestTerrariumBuilder()
            .with_creature("alice")
            .with_creature("bob")
            .with_separate_graphs()
            .build()
        )
        try:
            out = await cl.disconnect_creatures(t, "alice", "bob")
            assert out.delta_kind == "nothing"
            assert out.channels == []
        finally:
            await t.shutdown()


# ── remove_channel_from_graph ─────────────────────────────────


class TestRemoveChannelFromGraph:
    async def test_unknown_graph(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        try:
            with pytest.raises(KeyError, match="graph"):
                await cl.remove_channel_from_graph(t, "ghost", "ch")
        finally:
            await t.shutdown()
