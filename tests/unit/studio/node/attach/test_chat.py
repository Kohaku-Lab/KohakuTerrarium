"""Unit tests for the chat stream and the websocket side of a creature attachment."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.modules.output.widgets.service import WidgetRecord
from kohakuterrarium.studio.attach import io as io_mod
from kohakuterrarium.testing.output import OutputRecorder
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from kohakuterrarium.terrarium.events import EngineEvent, EventKind
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.node.stream import NodeStream
from kohakuterrarium.terrarium.service.service import (
    CreatureInfo,
    LocalTerrariumService,
)


class _FakeWebSocket:
    def __init__(self, frames=None):
        self._frames = list(frames or [])
        self.sent = []

    async def receive_json(self):
        if not self._frames:
            # Leave once the server had the time to answer.
            await asyncio.sleep(0.05)
            raise RuntimeError("disconnect")
        return self._frames.pop(0)

    async def send_text(self, text):
        await self.send_json(json.loads(text))

    async def send_json(self, data):
        self.sent.append(data)


class _SlowWebSocket(_FakeWebSocket):
    """Yields before each frame so the forward task can send queued frames."""

    async def receive_json(self):
        await asyncio.sleep(0.01)
        return await super().receive_json()


# ── attach_io: standalone local path ────────────────────────


class TestAttachIoLocal:

    async def test_widget_frames_reach_the_targeted_creature(self):
        t = await (
            TestTerrariumBuilder().with_creature("alice").with_creature("bob").build()
        )
        svc = LocalTerrariumService(t)
        try:
            routers = {}
            for cid in ("alice", "bob"):
                ag = t.get_creature(cid).agent
                router = OutputRouter(OutputRecorder())
                router.widgets.bind_agent(ag)
                router.widgets.registry.add(
                    WidgetRecord(widget_id=f"w_{cid}", renderer="kt.ui")
                )
                ag.output_router = router
                ag.config = SimpleNamespace(model="m", name=cid)
                routers[cid] = router
            hellos = []
            routers["bob"].add_renderers_listener(lambda old, new: hellos.append(new))
            ws = _SlowWebSocket(
                frames=[
                    {"type": "client_hello", "renderers": {"kt.ui": 1}},
                    {
                        "type": "widget_msg",
                        "target": "bob",
                        "event_id": "w_bob",
                        "name": "submit",
                        "data": {"v": 1},
                        "origin": "app",
                    },
                    {
                        "type": "widget_state",
                        "target": "bob",
                        "event_id": "w_bob",
                        "state": {"tab": 2},
                    },
                    {"type": "widget_msg", "event_id": "w_alice", "name": ""},
                ]
            )
            with pytest.raises(RuntimeError):
                await io_mod.attach_io(ws, svc, "_", "alice")
            await routers["bob"].widgets.drain()
            acks = [f for f in ws.sent if f.get("type") == "widget_ack"]
            assert [(a["event_id"], a["kind"], a["status"]) for a in acks] == [
                ("w_bob", "message", "dropped"),
                ("w_alice", "message", "unknown"),
            ]
            bob = routers["bob"].widgets.registry.get("w_bob")
            assert bob.state == {"tab": 2}
            assert hellos[0] == {"kt.ui": 1}, "the hello reached sibling outputs too"
            assert hellos[-1] == {}, "detach removed the stream output"
        finally:
            await t.shutdown()

    async def test_an_answer_reaches_the_member_that_asked(self):
        """The tool of a member the client is not bound to waits for it."""
        t = await (
            TestTerrariumBuilder().with_creature("alice").with_creature("bob").build()
        )
        answered = []
        try:
            for cid in ("alice", "bob"):
                t.get_creature(cid).agent.output_router = SimpleNamespace(
                    add_secondary=lambda x: None,
                    remove_secondary=lambda x: None,
                    submit_reply_with_status=lambda reply, who=cid: (
                        answered.append((who, reply.event_id, reply.values))
                        or (True, "applied")
                    ),
                )
            frame = {"type": "ui_reply", "event_id": "e1", "values": {"ok": True}}
            ws = _FakeWebSocket(frames=[{**frame, "target": "bob"}, frame])
            with pytest.raises(RuntimeError):
                await io_mod.attach_io(ws, LocalTerrariumService(t), "_", "alice")
            assert answered == [
                ("bob", "e1", {"ok": True}),
                ("alice", "e1", {"ok": True}),
            ]
            acks = [f for f in ws.sent if f.get("type") == "ui_reply_ack"]
            assert [(a["source"], a["status"]) for a in acks] == [
                ("bob", "applied"),
                ("alice", "applied"),
            ]
        finally:
            await t.shutdown()

    async def test_multi_creature_graph_registers_channels_and_replays_history(
        self,
    ):
        # When the bound creature lives in a multi-creature graph with a
        # shared channel, attach_io must subscribe to the channel AND
        # replay its pre-existing history to the new connection.
        t = await (
            TestTerrariumBuilder()
            .with_creature("alice")
            .with_creature("bob")
            .with_channel("chat")
            .build()
        )
        svc = LocalTerrariumService(t)
        try:
            gid = t.get_creature("alice").graph_id
            ch = t._environments[gid].shared_channels.get("chat")
            # A message that happened BEFORE the WS attached.
            await ch.send(ChannelMessage(sender="bob", content="earlier"))

            for cid in ("alice", "bob"):
                ag = t.get_creature(cid).agent
                ag.output_router = SimpleNamespace(
                    add_secondary=lambda x: None,
                    remove_secondary=lambda x: None,
                    submit_reply_with_status=lambda r: (True, "ok"),
                )
                ag.config = SimpleNamespace(model="m")
            ws = _FakeWebSocket()  # disconnects immediately
            with pytest.raises(RuntimeError):
                await io_mod.attach_io(ws, svc, gid, "alice")
            # The pre-attach channel message was replayed as history.
            (earlier,) = [s for s in ws.sent if s.get("type") == "channel_message"]
            assert (earlier["content"], earlier["history"]) == ("earlier", True)
            # A replayed message keeps the time at which it was sent.
            assert earlier["ts"] == ch.history[0].timestamp.timestamp()
        finally:
            await t.shutdown()


# ── attach_io: the service finds the node ──────────────────


def _info(creature_id, name, graph_id="g1"):
    return CreatureInfo(
        creature_id=creature_id,
        name=name,
        graph_id=graph_id,
        is_running=True,
        is_privileged=False,
        parent_creature_id=None,
        listen_channels=(),
        send_channels=(),
    )


class _EndedStream(NodeStream):
    setup = {}

    async def __anext__(self):
        raise StopAsyncIteration

    async def aclose(self):
        return None


class _ServiceOfNodes:
    """Creatures that run on nodes; every stream ends at once."""

    def __init__(self, *infos):
        self._infos = infos
        self.opened = []

    async def list_creatures(self):
        return self._infos

    async def node_stream(self, name, args, *, creature):
        self.opened.append((name, args, creature))
        return _EndedStream()


class _ClosableSocket(_FakeWebSocket):
    closed = None

    async def receive_json(self):
        await asyncio.Event().wait()

    async def close(self, code=1000, reason=""):
        self.closed = code


class TestAttachIoAcrossNodes:
    @pytest.mark.parametrize("called", ["alice", "alice_1"])
    async def test_the_stream_is_opened_for_the_sessions_creature(self, called):
        service = _ServiceOfNodes(_info("bob_1", "bob"), _info("alice_1", "alice"))
        socket = _ClosableSocket()
        rights = CommandAuthority("user:7", False)
        await io_mod.attach_io(socket, service, "g1", called, authority=rights)
        args = {
            "session_id": "g1",
            "creature_id": "alice_1",
            "called": called,
            "authority": {"principal": "user:7", "is_operator": False},
        }
        assert service.opened == [("attach.chat", args, "alice_1")]
        assert socket.closed == 1000, "a stream that ended closes the websocket"

    async def test_a_creature_of_another_session_is_not_found(self):
        service = _ServiceOfNodes(_info("carol_1", "carol", "g2"))
        with pytest.raises(KeyError):
            await io_mod.attach_io(_FakeWebSocket(), service, "g1", "carol")
        assert service.opened == []


# ── attach_io: registrations are released when attach fails early ──


class _JsonStrictWebSocket:
    """Fails like Starlette when a frame is not JSON serialisable."""

    def __init__(self, *, fail_on_type=None):
        self.fail_on_type = fail_on_type
        self.sent = []

    async def send_text(self, text):
        await self.send_json(json.loads(text))

    async def send_json(self, data):
        if data.get("type") == self.fail_on_type:
            raise RuntimeError("client went away")
        json.dumps(data)
        self.sent.append(data)

    async def receive_json(self):
        await asyncio.sleep(0.05)
        raise RuntimeError("client went away")


class _NotJson:
    pass


async def _graph_with_channel():
    engine = await (
        TestTerrariumBuilder()
        .with_creature("alice")
        .with_creature("bob")
        .with_channel("ch")
        .with_connection("alice", "bob", channel="ch")
        .build()
    )
    alice = engine.get_creature("alice")
    channel = engine._environments[alice.graph_id].shared_channels.get("ch")
    return engine, alice, channel


def _registrations(engine, channel):
    sinks = {
        cid: len(engine.get_creature(cid).agent.output_router._secondary_outputs)
        for cid in engine._topology.graphs[
            engine.get_creature("alice").graph_id
        ].creature_ids
    }
    return sinks, len(channel._on_send_callbacks)


async def test_membership_changes_during_attach_and_disconnect():
    engine, alice, channel = await _graph_with_channel()
    before = _registrations(engine, channel)
    subscribers = len(engine._subscribers)
    bob = engine._creatures.pop("bob")
    router = bob.agent.output_router
    seen = asyncio.Event()

    class Socket(_FakeWebSocket):
        async def send_json(self, data):
            await super().send_json(data)
            if data.get("source") == "bob":
                seen.set()

        async def receive_json(self):
            if self._frames:
                return await super().receive_json()
            engine._creatures["bob"] = bob
            engine._emit(EngineEvent(kind=EventKind.CREATURE_ADDED, creature_id="bob"))
            await asyncio.wait_for(seen.wait(), timeout=10)
            assert router._secondary_outputs[-1].ui_renderers() == {"kt.ui": 1}
            engine._emit(
                EngineEvent(kind=EventKind.CREATURE_STARTED, creature_id="bob")
            )
            await asyncio.sleep(0)
            assert len(router._secondary_outputs) == before[0]["bob"] + 1
            engine._creatures["alice"] = SimpleNamespace(
                creature_id="alice", name="alice"
            )
            engine._emit(EngineEvent(kind=EventKind.TOPOLOGY_CHANGED))
            await asyncio.sleep(0)
            assert len(router._secondary_outputs) == before[0]["bob"]
            raise RuntimeError("disconnect")

    ws = Socket([{"type": "client_hello", "renderers": {"kt.ui": 1}}])
    try:
        with pytest.raises(RuntimeError, match="disconnect"):
            await io_mod.attach_io(
                ws, LocalTerrariumService(engine), alice.graph_id, "alice"
            )
        engine._creatures["alice"] = alice
        assert _registrations(engine, channel) == before
        assert len(engine._subscribers) == subscribers
    finally:
        engine._creatures.update(alice=alice, bob=bob)
        await engine.shutdown()


class TestAttachIoReleasesRegistrationsOnEarlyFailure:
    async def test_unserialisable_channel_history_leaves_no_sinks(self):
        engine, alice, channel = await _graph_with_channel()
        await channel.send(ChannelMessage(sender="human", content=[_NotJson()]))
        before = _registrations(engine, channel)

        socket = _JsonStrictWebSocket()
        with pytest.raises(RuntimeError, match="client went away"):
            await io_mod.attach_io(
                socket, LocalTerrariumService(engine), alice.graph_id, "alice"
            )

        # Only the frame that is not JSON is missing.
        kinds = {frame.get("activity_type") for frame in socket.sent}
        assert kinds == {"session_info"}
        assert _registrations(engine, channel) == before

    async def test_disconnect_during_session_info_leaves_no_sinks(self):
        engine, alice, channel = await _graph_with_channel()
        before = _registrations(engine, channel)

        with pytest.raises(RuntimeError, match="client went away"):
            await io_mod.attach_io(
                _JsonStrictWebSocket(fail_on_type="activity"),
                LocalTerrariumService(engine),
                alice.graph_id,
                "alice",
            )

        assert _registrations(engine, channel) == before
