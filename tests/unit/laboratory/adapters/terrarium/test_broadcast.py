"""Unit tests for :class:`TerrariumBroadcastAdapter`."""

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory._internal.client import RequestRefusedError
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory.delivery import held
from kohakuterrarium.laboratory.delivery.held import Delivery
from kohakuterrarium.laboratory.delivery.shelf import MessageShelf
from kohakuterrarium.laboratory.adapters.terrarium.broadcast import (
    TerrariumBroadcastAdapter,
)
from kohakuterrarium.terrarium.tools.context import machine_links
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.waiting import wait_until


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
            assert sorted((one["to"], one["type"]) for one in node.requests) == [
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


class _Peers(_FakeLabNode):
    """Peers that answer as ``answers`` says; those without an entry are away."""

    def __init__(self):
        super().__init__()
        self.answers = {}
        self.old = False
        # While it is closed, answers that are given arrive later.
        self.gate = None
        self.is_asked = False

    async def request(self, *, to_node, namespace, type, body, timeout):
        if to_node not in self.answers:
            raise RuntimeError("away")
        if type == "hears" and self.old:
            raise RequestRefusedError("not allowed")
        answer = self.answers[to_node]
        if "error" not in answer:
            self.requests.append((to_node, type, body))
        if self.gate is not None:
            self.is_asked = True
            await self.gate.wait()
        return answer

    def told(self):
        return [
            (to, body["message"]["content"])
            for to, type_, body in self.requests
            if type_ == "inject"
        ]


class TestWaitingMessages:
    """What waits is kept over the end of the sender's process."""

    @pytest.fixture(autouse=True)
    def _soon(self, monkeypatch):
        monkeypatch.setattr(held, "RETRY_SECONDS", 0.02)

    @asynccontextmanager
    async def _process(self, tmp_path):
        engine, node = await TestTerrariumBuilder().build(), _Peers()
        adapter = TerrariumBroadcastAdapter(engine, node)
        shelf = MessageShelf(tmp_path / "waiting.db")
        adapter.keep_on(shelf)
        try:
            yield adapter, node
        finally:
            adapter.detach()
            shelf.close()
            await engine.shutdown()

    @staticmethod
    async def _hear(adapter, peer, graph="r"):
        body = {"graph_id": "g", "channel": "news", "heard_in": graph}
        await adapter._dispatch(_app_msg("subscribe", body, peer))

    @staticmethod
    async def _send(adapter, text):
        message = {"content": text, "sender_id": "a", "message_id": text}
        return await adapter.forward_send("g", "news", message)

    async def test_the_next_process_sends_once_the_session_runs_again(self, tmp_path):
        async with self._process(tmp_path) as (adapter, _node):
            await self._hear(adapter, "p")
            for text in ("one", "two"):
                assert await self._send(adapter, text) == {"p": Delivery.HELD}
            assert adapter.waiting_of("a") == ["channel news on p"] * 2
            assert adapter.waiting_of("b") == []

        async with self._process(tmp_path) as (adapter, node):
            # The peer was started again too, and its session is not resumed yet.
            node.answers["p"] = {"error": {"kind": "not_running"}}
            await wait_until(lambda: adapter._not_yet)
            node.answers["p"] = {"ok": True}
            await asyncio.sleep(0.1)
            assert node.requests == []
            await self._hear(adapter, "p")
            await wait_until(lambda: adapter.waiting_of("a") == [])
            assert node.told() == [("p", "one"), ("p", "two")]

        async with self._process(tmp_path) as (adapter, node):
            assert adapter.waiting_of("a") == []

    async def test_many_tries_at_once_are_no_reason_to_give_up(
        self, tmp_path, monkeypatch
    ):
        """A machine that comes back may bring the team of another one."""
        monkeypatch.setattr(held, "RETRY_SECONDS", 60)
        async with self._process(tmp_path) as (adapter, node):
            await self._hear(adapter, "p")
            assert await self._send(adapter, "one") == {"p": Delivery.HELD}
            node.answers |= {
                "p": {"error": {"kind": "not_running"}},
                HOST_NODE_ID: {"awaited": False},
            }
            for _again in range(4):
                await adapter._dispatch(_app_msg("try_now", {}, HOST_NODE_ID))
                await asyncio.sleep(0.02)
            assert [to for to, *_ in node.requests] == [HOST_NODE_ID] * 3
            assert adapter.waiting_of("a") == ["channel news on p"]
            node.answers["p"] = {"ok": True}
            await self._hear(adapter, "p")
            await adapter._dispatch(_app_msg("try_now", {}, HOST_NODE_ID))
            await wait_until(lambda: node.told() == [("p", "one")], timeout=5)

    @pytest.mark.parametrize("kind", ["not_running", "not_found"])
    async def test_who_subscribes_while_an_old_answer_is_on_its_way_hears(
        self, tmp_path, kind
    ):
        """Fault: the answer from before the session ran put the message off for good."""
        async with self._process(tmp_path) as (adapter, node):
            await self._hear(adapter, "p")
            assert await self._send(adapter, "one") == {"p": Delivery.HELD}
            node.gate = asyncio.Event()
            node.answers |= {
                "p": {"error": {"kind": kind}},
                HOST_NODE_ID: {"awaited": False},
            }
            await wait_until(lambda: node.is_asked, timeout=5)
            await self._hear(adapter, "p")
            node.answers["p"] = {"ok": True}
            node.gate.set()
            await wait_until(lambda: node.told() == [("p", "one")], timeout=5)

    async def test_a_host_of_an_older_version_loses_nothing(self, tmp_path):
        async with self._process(tmp_path) as (adapter, node):
            await self._hear(adapter, "p")
            assert await self._send(adapter, "one") == {"p": Delivery.HELD}
            node.old, node.answers["p"] = True, {"ok": True}
            await wait_until(lambda: node.told() == [("p", "one")])

    async def test_messages_follow_a_session_to_another_machine(self, tmp_path):
        async with self._process(tmp_path) as (adapter, node):
            await self._hear(adapter, "p")
            assert await self._send(adapter, "one") == {"p": Delivery.HELD}
            node.answers["q"] = {"ok": True}
            await self._hear(adapter, "q", graph="other")
            assert adapter.peers_for("g", "news") == {"p", "q"}
            await self._hear(adapter, "q")
            assert adapter.peers_for("g", "news") == {"q"}
            await wait_until(lambda: node.told() == [("q", "one")])

    async def test_they_follow_each_of_two_sessions_of_one_machine(self, tmp_path):
        async with self._process(tmp_path) as (adapter, node):
            for session in ("r", "s"):
                await self._hear(adapter, "p", graph=session)
            assert await self._send(adapter, "one") == {"p": Delivery.HELD}
            node.answers |= {"q": {"ok": True}, "t": {"ok": True}}
            await self._hear(adapter, "q", graph="r")
            await wait_until(lambda: node.told() == [("q", "one")], timeout=5)
            assert adapter.waiting_of("a") == ["channel news on p"]
            await self._hear(adapter, "t", graph="s")
            await wait_until(
                lambda: node.told() == [("q", "one"), ("t", "one")], timeout=5
            )
            await wait_until(lambda: adapter.waiting_of("a") == [], timeout=5)
            assert adapter.peers_for("g", "news") == {"q", "t"}

    async def test_they_follow_a_session_that_moves_on_before_they_arrive(
        self, tmp_path
    ):
        async with self._process(tmp_path) as (adapter, node):
            for machine in ("p", "q"):
                await self._hear(adapter, machine)
                await self._send(adapter, f"for {machine}")
            node.answers["t"] = {"ok": True}
            await self._hear(adapter, "t")
            await wait_until(lambda: adapter.waiting_of("a") == [], timeout=5)
            assert sorted(node.told()) == [("t", "for p"), ("t", "for q")]

    async def test_they_follow_one_that_moved_while_the_speaker_did_not_run(
        self, tmp_path
    ):
        session = SimpleNamespace(meta={}, path=None, close=lambda **_how: None)
        async with self._process(tmp_path) as (adapter, _node):
            adapter._engine._session_stores["g"] = session
            await self._hear(adapter, "p")
            await self._hear(adapter, "s", graph="another")
            adapter._engine._session_stores.clear()

        async with self._process(tmp_path) as (adapter, node):
            adapter._engine._session_stores["g"] = session
            how = await self._send(adapter, "one")
            assert how == {"p": Delivery.HELD, "s": Delivery.HELD}
            node.answers["q"] = {"ok": True}
            await self._hear(adapter, "q")
            assert adapter.peers_for("g", "news") == {"q", "s"}
            await wait_until(lambda: node.told() == [("q", "one")])
            assert adapter.waiting_of("a") == ["channel news on s"]
            adapter._engine._session_stores.clear()

    async def test_what_nobody_hears_any_more_is_given_up(self, tmp_path):
        async with self._process(tmp_path) as (adapter, node):
            await self._hear(adapter, "p")
            assert await self._send(adapter, "one") == {"p": Delivery.HELD}
            body = {"graph_id": "g", "channel": "news"}
            await adapter._dispatch(_app_msg("unsubscribe", body, "p"))
            # Its sender can be told only once its session runs here.
            await asyncio.sleep(0.1)
            assert adapter.waiting_of("a") == ["channel news on p"]
            adapter._engine._topology.graphs["g"] = SimpleNamespace(channels={})
            await wait_until(lambda: adapter.waiting_of("a") == [])
            assert node.told() == []
            del adapter._engine._topology.graphs["g"]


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
            await adapter.proxy_subscribe("proxy", "peer", "g", "c", "mine", {"theirs"})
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
                "others": ["theirs"],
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
            assert resp["error"]["kind"] == "not_running"
            # One that was heard here since the start is gone for good.
            await adapter.subscribe_remote("ctrl", "g-peer", "ghost", "g-gone")
            where = {"graph_id": "g-peer", "channel": "ghost"}
            resp = await adapter._dispatch(_app_msg("hears", where))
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
                    "message": {
                        "sender": "p",
                        "content": content,
                        "message_id": content,
                    },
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
            # The second was resumed after the first: for it the words come again.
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
