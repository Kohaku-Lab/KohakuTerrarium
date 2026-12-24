"""Coverage tests for the uncovered branches of
:mod:`kohakuterrarium.terrarium.channels.channels`.

Focus: the ``_persist`` on_send callback (lines 92-162), merge listener
registration, and intra-graph branches that the existing engine-based
tests don't reach.
"""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.environment import Environment
from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.terrarium.channels import channels as channels_mod
from kohakuterrarium.terrarium.graph.topology import ChannelInfo
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder

# ── _persist callback ─────────────────────────────────────────


class _FakeStore:
    def __init__(self, fail=False):
        self.saved = []
        self._fail = fail

    def save_channel_message(self, channel_name, payload):
        if self._fail:
            raise RuntimeError("store broken")
        self.saved.append((channel_name, payload))


class _FakeEngine:
    def __init__(self, store=None, broadcast_adapter=None):
        self._session_stores = {"g1": store} if store else {}
        self._broadcast_adapter = broadcast_adapter
        self.emitted = []

    def _emit(self, ev):
        self.emitted.append(ev)


class _FakeBroadcast:
    def __init__(self, peers=True):
        self._peers = peers
        self.forwarded = []

    def peers_for(self, gid, name):
        return self._peers

    async def forward_send(self, gid, name, payload):
        self.forwarded.append((gid, name, payload))


def _make_channel(maxsize=0):
    env = Environment(env_id="env-1")
    info = ChannelInfo(name="chat", description="d")
    return channels_mod.register_channel_in_environment(env.shared_channels, info)


class TestPersistCallback:

    async def test_persist_non_serializable_content_coerced(self):
        store = _FakeStore()
        eng = _FakeEngine(store=store)
        ch = _make_channel()
        channels_mod._ensure_channel_persistence(ch, eng, "g1")

        from kohakuterrarium.core.channel import ChannelMessage

        class _Weird:
            def __str__(self):
                return "weird-repr"

        msg = ChannelMessage(sender="a", content=_Weird())
        await ch.send(msg)
        payload = store.saved[0][1]
        assert payload["content"] == "weird-repr"

    async def test_persist_store_failure_swallowed(self):
        store = _FakeStore(fail=True)
        eng = _FakeEngine(store=store)
        ch = _make_channel()
        channels_mod._ensure_channel_persistence(ch, eng, "g1")

        from kohakuterrarium.core.channel import ChannelMessage

        # Should not raise.
        await ch.send(ChannelMessage(sender="a", content="x"))

    async def test_persist_skips_injected_messages(self):
        bc = _FakeBroadcast(peers=True)
        eng = _FakeEngine(store=None, broadcast_adapter=bc)
        ch = _make_channel()
        channels_mod._ensure_channel_persistence(ch, eng, "g1")

        from kohakuterrarium.core.channel import ChannelMessage

        msg = ChannelMessage(sender="peer", content="from-peer")
        msg._injected = True
        await ch.send(msg)
        await asyncio.sleep(0.05)
        assert bc.forwarded == []


# ── merge listeners ───────────────────────────────────────────


class TestMergeListeners:

    def test_promote_swallows_listener_exception(self):
        def boom(sid):
            raise RuntimeError("oops")

        channels_mod._merge_listeners.clear()
        channels_mod.register_merge_listener(boom)
        try:
            channels_mod._promote_session_kind_after_merge("g1")
        finally:
            channels_mod._merge_listeners.clear()


# ── connect/disconnect via real engine (merge path) ──────────


class TestConnectMerge:

    async def test_persisted_duplicate_names_fail_before_merge(self):
        t = await (
            TestTerrariumBuilder()
            .with_creature("alice")
            .with_creature("bob")
            .with_separate_graphs()
            .build()
        )
        try:
            t.get_creature("bob").name = "alice"
            before = {c.creature_id: c.graph_id for c in t.list_creatures()}
            for graph in t.list_graphs():
                t._session_stores[graph.graph_id] = object()

            with pytest.raises(SessionNotResumableError, match="duplicate"):
                await channels_mod.ensure_same_graph(t, "alice", "bob")

            assert {c.creature_id: c.graph_id for c in t.list_creatures()} == before
        finally:
            t._session_stores.clear()
            await t.shutdown()

    async def test_config_alias_conflict_fails_before_merge(self):
        t = await (
            TestTerrariumBuilder()
            .with_creature("alice")
            .with_creature("bob")
            .with_separate_graphs()
            .build()
        )
        try:
            t.get_creature("bob").config = SimpleNamespace(name="alice")
            before = {c.creature_id: c.graph_id for c in t.list_creatures()}

            with pytest.raises(ValueError, match="already contains"):
                await channels_mod.ensure_same_graph(t, "alice", "bob")

            assert {c.creature_id: c.graph_id for c in t.list_creatures()} == before
        finally:
            await t.shutdown()
