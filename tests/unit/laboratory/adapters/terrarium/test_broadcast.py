"""Unit tests for :class:`TerrariumBroadcastAdapter`."""

import pytest

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory.delivery.held import Delivery
from kohakuterrarium.laboratory.adapters.terrarium.broadcast import (
    TerrariumBroadcastAdapter,
)
from kohakuterrarium.terrarium.tools.context import machine_links
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


class _FakeLabNode:
    def __init__(self, request_resp=None, request_fail=False):
        self.app_extensions = {}
        self.notifications = []
        self.requests = []
        self._request_resp = request_resp or {"ok": True}
        self._request_fail = request_fail

    def register_app_extension(self, ns, handler):
        self.app_extensions[ns] = handler

    def unregister_app_extension(self, ns):
        return self.app_extensions.pop(ns, None) is not None

    async def notify(self, *, to_node, namespace, type, body):
        self.notifications.append(
            {"to": to_node, "namespace": namespace, "type": type, "body": body}
        )

    async def request(self, *, to_node, namespace, type, body, timeout):
        self.requests.append(
            {"to": to_node, "namespace": namespace, "type": type, "body": body}
        )
        if self._request_fail:
            raise RuntimeError("request failed")
        return self._request_resp


def _app_msg(type_, body, sender="ctrl"):
    return AppMessage(
        sender_node=sender,
        namespace="terrarium.broadcast",
        type=type_,
        body=body,
        request_id="r1",
        in_reply_to=None,
    )


# ── construction / detach ────────────────────────────────────


class TestLifecycle:
    async def test_init_stashes_on_engine(self):
        t = await TestTerrariumBuilder().build()
        node = _FakeLabNode()
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            assert t._broadcast_adapter is adapter
            adapter.detach()
            assert t._broadcast_adapter is None
        finally:
            await t.shutdown()


# ── subscribe / unsubscribe via APP ─────────────────────────


class TestSubscribeOps:
    async def test_subscribe_records_sender(self):
        t = await TestTerrariumBuilder().build()
        node = _FakeLabNode()
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            resp = await adapter._dispatch(
                _app_msg(
                    "subscribe",
                    {"graph_id": "g1", "channel": "chat"},
                    sender="peer-1",
                )
            )
            assert resp["subscribed"] is True
            assert "peer-1" in adapter.peers_for("g1", "chat")
        finally:
            adapter.detach()
            await t.shutdown()

    async def test_links_name_the_machines_of_a_graph_in_both_directions(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        adapter = TerrariumBroadcastAdapter(t, _FakeLabNode({"subscribed": True}))
        gid = t["alice"].graph_id
        for channel in ("chat", "tasks"):
            await t.add_channel(gid, channel)
        try:
            for graph, channel in ((gid, "chat"), ("other", "news")):
                await adapter._dispatch(
                    _app_msg("subscribe", {"graph_id": graph, "channel": channel}, "p1")
                )
            await adapter.subscribe_remote("p2", "far", "tasks", gid)
            # A graph recorded under its id from before a merge.
            await adapter.subscribe_remote("p2", "far", "chat", gid)
            key = ("p2", "far", "chat")
            adapter._targets[key] = {"old": adapter._targets[key][gid]}
            assert adapter.links_of(gid) == {"p1": {"chat"}, "p2": {"tasks", "chat"}}
            assert machine_links(t, gid) == {"p1": ["chat"], "p2": ["chat", "tasks"]}
            await adapter.unsubscribe_remote("p2", "far", "tasks", gid)
            assert adapter.links_of(gid)["p2"] == {"chat"}
            await t.remove_channel(gid, "chat")
            assert "p2" not in adapter.links_of(gid)
        finally:
            adapter.detach()
        assert machine_links(t, gid) == {}
        await t.shutdown()

    async def test_unsubscribe_removes_sender(self):
        t = await TestTerrariumBuilder().build()
        node = _FakeLabNode()
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            await adapter._dispatch(
                _app_msg(
                    "subscribe",
                    {"graph_id": "g1", "channel": "chat"},
                    sender="peer-1",
                )
            )
            resp = await adapter._dispatch(
                _app_msg(
                    "unsubscribe",
                    {"graph_id": "g1", "channel": "chat"},
                    sender="peer-1",
                )
            )
            assert resp["unsubscribed"] is True
            assert adapter.peers_for("g1", "chat") == set()
        finally:
            adapter.detach()
            await t.shutdown()

    async def test_unsubscribe_unknown_silent(self):
        t = await TestTerrariumBuilder().build()
        node = _FakeLabNode()
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            resp = await adapter._dispatch(
                _app_msg(
                    "unsubscribe",
                    {"graph_id": "ghost", "channel": "x"},
                    sender="p",
                )
            )
            assert resp["unsubscribed"] is True
        finally:
            adapter.detach()
            await t.shutdown()


# ── forward_send ─────────────────────────────────────────────


class TestForwardSend:
    async def test_no_subscribers_returns_silently(self):
        t = await TestTerrariumBuilder().build()
        node = _FakeLabNode()
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            await adapter.forward_send("g1", "chat", {"x": 1})
            assert node.notifications == []
        finally:
            adapter.detach()
            await t.shutdown()

    async def test_fans_out_to_each_peer(self):
        t = await TestTerrariumBuilder().build()
        node = _FakeLabNode()
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            adapter._subs[("g1", "chat")] = {"p1", "p2"}
            missed = await adapter.forward_send("g1", "chat", {"sender": "a"})
            assert missed == {"p1": Delivery.ARRIVED, "p2": Delivery.ARRIVED}
            assert [(one["to"], one["type"]) for one in node.requests] == [
                ("p1", "inject"),
                ("p2", "inject"),
            ]
        finally:
            adapter.detach()
            await t.shutdown()

    @pytest.mark.parametrize(
        "node, outcome, stays",
        [
            (_FakeLabNode(request_fail=True), Delivery.HELD, True),
            (
                _FakeLabNode(request_resp={"error": {"kind": "broadcast"}}),
                Delivery.LOST,
                True,
            ),
            (
                _FakeLabNode(request_resp={"error": {"kind": "not_found"}}),
                Delivery.LOST,
                False,
            ),
        ],
    )
    async def test_a_peer_that_does_not_confirm_is_named(self, node, outcome, stays):
        t = await TestTerrariumBuilder().build()
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            adapter._subs[("g1", "chat")] = {"p1"}
            assert await adapter.forward_send("g1", "chat", {"x": 1}) == {"p1": outcome}
            assert adapter.peers_for("g1", "chat") == ({"p1"} if stays else set())
        finally:
            adapter.detach()
            await t.shutdown()


# ── subscribe_remote / unsubscribe_remote ────────────────────


class TestSubscribeRemote:
    async def test_subscribe_remote_records_my_subs(self):
        t = await TestTerrariumBuilder().build()
        node = _FakeLabNode(request_resp={"ok": True})
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            await adapter.subscribe_remote("peer-1", "g1", "chat")
            assert "peer-1" in adapter._my_subs[("g1", "chat")]
        finally:
            adapter.detach()
            await t.shutdown()

    async def test_subscribe_remote_error_raises(self):
        t = await TestTerrariumBuilder().build()
        node = _FakeLabNode(request_resp={"error": "bad"})
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            with pytest.raises(RuntimeError):
                await adapter.subscribe_remote("peer-1", "g1", "chat")
        finally:
            adapter.detach()
            await t.shutdown()

    async def test_unsubscribe_remote_clears_my_subs(self):
        t = await TestTerrariumBuilder().build()
        node = _FakeLabNode()
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            adapter._my_subs[("g1", "chat")] = {"peer-1"}
            await adapter.unsubscribe_remote("peer-1", "g1", "chat")
            assert ("g1", "chat") not in adapter._my_subs
        finally:
            adapter.detach()
            await t.shutdown()

    async def test_unsubscribe_remote_swallows_request_failure(self):
        t = await TestTerrariumBuilder().build()
        node = _FakeLabNode(request_fail=True)
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            adapter._my_subs[("g1", "chat")] = {"peer-1"}
            # Should not raise even when the RPC errors.
            await adapter.unsubscribe_remote("peer-1", "g1", "chat")
            # Local bookkeeping still cleared.
            assert ("g1", "chat") not in adapter._my_subs
        finally:
            adapter.detach()
            await t.shutdown()


# ── proxy_subscribe / proxy_unsubscribe ─────────────────────


class TestProxyOps:
    async def test_proxy_subscribe(self):
        t = await TestTerrariumBuilder().build()
        node = _FakeLabNode(request_resp={"ok": True})
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            await adapter.proxy_subscribe("proxy", "peer", "g", "c", "mine")
            # The proxy RPC is forwarded to the proxy node as a
            # proxy_subscribe request carrying the peer + graph + channel.
            assert len(node.requests) == 1
            req = node.requests[0]
            assert req["to"] == "proxy"
            assert req["namespace"] == "terrarium.broadcast"
            assert req["type"] == "proxy_subscribe"
            assert req["body"] == {
                "peer": "peer",
                "graph_id": "g",
                "channel": "c",
                "target_graph_id": "mine",
            }
        finally:
            adapter.detach()
            await t.shutdown()

    async def test_proxy_subscribe_error_raises(self):
        t = await TestTerrariumBuilder().build()
        node = _FakeLabNode(request_resp={"error": "bad"})
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            with pytest.raises(RuntimeError):
                await adapter.proxy_subscribe("p", "x", "g", "c", "mine")
        finally:
            adapter.detach()
            await t.shutdown()

    async def test_proxy_unsubscribe_failure_silent(self):
        t = await TestTerrariumBuilder().build()
        node = _FakeLabNode(request_fail=True)
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            # Should not raise.
            await adapter.proxy_unsubscribe("p", "x", "g", "c", "mine")
        finally:
            adapter.detach()
            await t.shutdown()


# ── _dispatch: unknown, proxy_subscribe, proxy_unsubscribe ───


class TestDispatchExtras:
    async def test_unknown_type(self):
        t = await TestTerrariumBuilder().build()
        node = _FakeLabNode()
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            resp = await adapter._dispatch(_app_msg("garbage", {}))
            assert resp["error"]["kind"] == "unknown_type"
        finally:
            adapter.detach()
            await t.shutdown()

    async def test_proxy_subscribe_dispatches_through(self):
        t = await TestTerrariumBuilder().build()
        node = _FakeLabNode(request_resp={"ok": True})
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            resp = await adapter._dispatch(
                _app_msg(
                    "proxy_subscribe",
                    {"peer": "p", "graph_id": "g", "channel": "c"},
                )
            )
            assert resp["subscribed"] is True
        finally:
            adapter.detach()
            await t.shutdown()

    async def test_proxy_unsubscribe_dispatches_through(self):
        t = await TestTerrariumBuilder().build()
        node = _FakeLabNode()
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            resp = await adapter._dispatch(
                _app_msg(
                    "proxy_unsubscribe",
                    {"peer": "p", "graph_id": "g", "channel": "c"},
                )
            )
            assert resp["unsubscribed"] is True
        finally:
            adapter.detach()
            await t.shutdown()


# ── _op_inject ──────────────────────────────────────────────


class TestOpInject:
    async def test_inject_unknown_channel(self):
        t = await TestTerrariumBuilder().build()
        node = _FakeLabNode()
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            resp = await adapter._dispatch(
                _app_msg("inject", {"channel": "ghost", "message": {}})
            )
            assert resp["error"]["kind"] == "not_found"
        finally:
            adapter.detach()
            await t.shutdown()

    async def test_inject_into_local_channel(self):
        t = await (
            TestTerrariumBuilder().with_creature("alice").with_channel("chat").build()
        )
        node = _FakeLabNode()
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            await adapter.subscribe_remote(
                "ctrl", "g-peer", "chat", t.get_creature("alice").graph_id
            )
            resp = await adapter._dispatch(
                _app_msg(
                    "inject",
                    {
                        "graph_id": "g-peer",
                        "channel": "chat",
                        "message": {
                            "sender": "peer-alice",
                            "content": "hi",
                            "message_id": "m1",
                            "timestamp": "2026-01-01T00:00:00",
                        },
                    },
                )
            )
            assert resp["injected"] is True
        finally:
            adapter.detach()
            await t.shutdown()

    async def test_inject_with_invalid_timestamp_falls_back(self):
        t = await (
            TestTerrariumBuilder().with_creature("alice").with_channel("chat").build()
        )
        node = _FakeLabNode()
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            await adapter.subscribe_remote(
                "ctrl", "g-peer", "chat", t.get_creature("alice").graph_id
            )
            resp = await adapter._dispatch(
                _app_msg(
                    "inject",
                    {
                        "graph_id": "g-peer",
                        "channel": "chat",
                        "message": {
                            "sender": "p",
                            "content": "x",
                            "timestamp": "not-a-date",
                        },
                    },
                )
            )
            assert resp["injected"] is True
        finally:
            adapter.detach()
            await t.shutdown()

    async def test_inject_with_no_timestamp(self):
        t = await (
            TestTerrariumBuilder().with_creature("alice").with_channel("chat").build()
        )
        node = _FakeLabNode()
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            await adapter.subscribe_remote(
                "ctrl", "g-peer", "chat", t.get_creature("alice").graph_id
            )
            resp = await adapter._dispatch(
                _app_msg(
                    "inject",
                    {
                        "graph_id": "g-peer",
                        "channel": "chat",
                        "message": {"sender": "p", "content": "x"},
                    },
                )
            )
            assert resp["injected"] is True
        finally:
            adapter.detach()
            await t.shutdown()


class TestInjectTargets:
    """A peer's message reaches only the sessions subscribed to it."""

    @staticmethod
    async def _two_sessions():
        engine = await (
            TestTerrariumBuilder()
            .with_creature("stranger")
            .with_creature("member")
            .with_separate_graphs()
            .build()
        )
        gids = [engine.get_creature(n).graph_id for n in ("stranger", "member")]
        for gid in gids:
            await engine.add_channel(gid, "chat")
        return engine, gids

    @staticmethod
    def _heard(engine, gid):
        channel = engine._environments[gid].shared_channels.get("chat")
        return [m.content for m in channel.history]

    @staticmethod
    async def _inject(adapter, content, graph_id="g-peer"):
        return await adapter._dispatch(
            _app_msg(
                "inject",
                {
                    "graph_id": graph_id,
                    "channel": "chat",
                    "message": {"sender": "p", "content": content},
                },
                sender="w-peer",
            )
        )

    async def test_same_channel_name_in_another_session_hears_nothing(self):
        engine, (stranger, member) = await self._two_sessions()
        adapter = TerrariumBroadcastAdapter(engine, _FakeLabNode())
        try:
            # Without a subscription no session of this node is a target.
            assert "error" in await self._inject(adapter, "nobody asked")

            await adapter.subscribe_remote("w-peer", "g-peer", "chat", member)
            assert "error" in await self._inject(adapter, "other", graph_id="g-other")
            assert "error" not in await self._inject(adapter, "hello")
            assert self._heard(engine, member) == ["hello"]
            assert self._heard(engine, stranger) == []

            await adapter.unsubscribe_remote("w-peer", "g-peer", "chat", member)
            assert "error" in await self._inject(adapter, "late")
            assert self._heard(engine, stranger) == []
        finally:
            adapter.detach()
            await engine.shutdown()

    async def test_each_subscribed_session_is_fed_and_dropped_on_its_own(self):
        engine, (first, second) = await self._two_sessions()
        node = _FakeLabNode()
        adapter = TerrariumBroadcastAdapter(engine, node)
        try:
            for gid in (first, second):
                await adapter.subscribe_remote("w-peer", "g-peer", "chat", gid)
            await self._inject(adapter, "both")
            await adapter.unsubscribe_remote("w-peer", "g-peer", "chat", first)
            assert not [r for r in node.requests if r["type"] == "unsubscribe"]
            await self._inject(adapter, "second only")
            assert self._heard(engine, first) == ["both"]
            assert self._heard(engine, second) == ["both", "second only"]
        finally:
            adapter.detach()
            await engine.shutdown()

    async def test_merged_session_keeps_hearing_and_can_unsubscribe(self):
        engine, (first, second) = await self._two_sessions()
        adapter = TerrariumBroadcastAdapter(engine, _FakeLabNode())
        try:
            await adapter.subscribe_remote("w-peer", "g-peer", "chat", second)
            await engine.remove_channel(first, "chat")
            await engine.connect("stranger", "member", channel="link")
            kept = engine.get_creature("member").graph_id
            assert kept == first
            await self._inject(adapter, "after merge")
            assert self._heard(engine, kept) == ["after merge"]
            await adapter.unsubscribe_remote("w-peer", "g-peer", "chat", kept)
            assert "error" in await self._inject(adapter, "late")
        finally:
            adapter.detach()
            await engine.shutdown()

    async def test_failed_subscribe_leaves_no_target(self):
        engine, (_stranger, member) = await self._two_sessions()
        adapter = TerrariumBroadcastAdapter(engine, _FakeLabNode(request_fail=True))
        try:
            with pytest.raises(RuntimeError):
                await adapter.subscribe_remote("w-peer", "g-peer", "chat", member)
            assert "error" in await self._inject(adapter, "x")
        finally:
            adapter.detach()
            await engine.shutdown()

    async def test_host_without_targets_feeds_only_an_unambiguous_channel(self):
        engine, (stranger, member) = await self._two_sessions()
        adapter = TerrariumBroadcastAdapter(engine, _FakeLabNode())
        try:
            await adapter.subscribe_remote("w-peer", "g-peer", "chat")
            assert "error" in await self._inject(adapter, "whose?")
            await engine.remove_channel(stranger, "chat")
            assert "error" not in await self._inject(adapter, "yours")
            assert self._heard(engine, member) == ["yours"]
        finally:
            adapter.detach()
            await engine.shutdown()


# ── error mapping + channel-scan resilience ─────────────────


class TestBroadcastErrorMapping:
    async def test_value_error_maps_to_invalid(self):
        t = await TestTerrariumBuilder().build()
        node = _FakeLabNode()
        try:
            adapter = TerrariumBroadcastAdapter(t, node)

            async def _boom(sender_node, body):
                raise ValueError("bad inject payload")

            adapter._op_inject = _boom
            resp = await adapter._dispatch(_app_msg("inject", {"channel": "c"}))
            assert resp["error"]["kind"] == "invalid"
            assert "bad inject payload" in resp["error"]["message"]
        finally:
            adapter.detach()
            await t.shutdown()

    async def test_channel_scan_skips_env_without_shared_channels(self):
        # _find_channel scans every environment; an environment missing
        # its ``shared_channels`` registry must be skipped, not crash
        # the lookup.
        t = await TestTerrariumBuilder().with_creature("alice").build()
        node = _FakeLabNode()
        try:
            adapter = TerrariumBroadcastAdapter(t, node)
            from types import SimpleNamespace

            # Inject a degenerate environment with no shared_channels.
            t._environments["broken-env"] = SimpleNamespace()
            resp = await adapter._dispatch(
                _app_msg(
                    "inject",
                    {
                        "channel": "no-such-channel",
                        "message": {"sender": "p", "content": "x"},
                    },
                )
            )
            # The broken env was skipped; the unknown channel still
            # surfaces as a clean error rather than an AttributeError.
            assert "error" in resp
        finally:
            adapter.detach()
            await t.shutdown()
