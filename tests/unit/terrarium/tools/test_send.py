"""Unit tests for ``group_send`` and ``send_channel``.

Patches resolve_* helpers to avoid full engine setup; focuses on
branch behaviour (privilege gates, error formatting, dispatch).
"""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock


import kohakuterrarium.terrarium.tools.send as send_mod


class _FakeCreature:
    def __init__(
        self,
        cid="cid",
        name="alice",
        graph_id="g1",
        is_privileged=False,
        is_running=True,
        listen_channels=None,
        send_channels=None,
    ):
        self.creature_id = cid
        self.name = name
        self.graph_id = graph_id
        self.is_privileged = is_privileged
        self.is_running = is_running
        self.listen_channels = listen_channels or []
        self.send_channels = send_channels or []
        self.agent = SimpleNamespace(
            _process_event=AsyncMock(),
            trigger_manager=SimpleNamespace(_triggers={}),
        )


class _FakeChannelInfo:
    def __init__(self, name="chat", description="d", closed=False):
        self.name = name
        self.description = description
        self.creator = None
        self.closed = closed


class _FakeGraph:
    def __init__(self, gid="g1", channels=None, send_edges=None, listen_edges=None):
        self.graph_id = gid
        self.creature_ids = {"caller", "target"}
        self.channels = channels or {}
        self.send_edges = send_edges or {}
        self.listen_edges = listen_edges or {}
        self.parent_links = {}


class _FakeEngine:
    def __init__(self):
        self.add_channel = AsyncMock(return_value=_FakeChannelInfo())
        self.remove_channel = AsyncMock(return_value=SimpleNamespace(kind="nothing"))
        self.connect = AsyncMock()
        self.wire_output = AsyncMock(return_value="edge-1")
        self.unwire_output = AsyncMock(return_value=True)
        self._environments = {}
        self._creatures = {}
        self._topology = SimpleNamespace()
        self.emitted = []

    def _emit(self, event):
        self.emitted.append(event)


def _gctx(
    caller=None,
    engine=None,
    graph=None,
):
    return SimpleNamespace(
        engine=engine or _FakeEngine(),
        caller=caller
        or _FakeCreature(cid="caller", name="root", is_privileged=True, graph_id="g1"),
        graph=graph or _FakeGraph(),
    )


def _parse(r):
    return json.loads(r.output)


# ─── group_send ──────────────────────────────────────────────


class TestGroupSend:
    async def test_resolve_error(self, monkeypatch):
        sentinel = send_mod.err("bad")
        monkeypatch.setattr(
            send_mod, "resolve_or_error", lambda c, **_: (None, sentinel)
        )
        r = await send_mod.GroupSendTool()._execute({"to": "x", "message": "m"})
        assert r.error == "bad"

    async def test_missing_fields(self, monkeypatch):
        monkeypatch.setattr(
            send_mod, "resolve_or_error", lambda c, **_: (_gctx(), None)
        )
        r = await send_mod.GroupSendTool()._execute({"to": "", "message": None})
        assert "are required" in r.error

    async def test_target_not_in_group(self, monkeypatch):
        monkeypatch.setattr(
            send_mod, "resolve_or_error", lambda c, **_: (_gctx(), None)
        )
        monkeypatch.setattr(
            send_mod,
            "resolve_target_or_error",
            lambda g, n: (None, send_mod.err("not in your group")),
        )
        r = await send_mod.GroupSendTool()._execute({"to": "ghost", "message": "m"})
        assert "not in your group" in r.error

    async def test_self_send_is_rejected(self, monkeypatch):
        caller = _FakeCreature(cid="caller", name="caller")
        gctx = _gctx(caller=caller)
        monkeypatch.setattr(send_mod, "resolve_or_error", lambda c, **_: (gctx, None))
        monkeypatch.setattr(
            send_mod,
            "resolve_target_or_error",
            lambda g, n: (caller, None),
        )
        result = await send_mod.GroupSendTool()._execute(
            {"to": "caller", "message": "loop"}
        )
        assert "cannot target the caller itself" in result.error
        caller.agent._process_event.assert_not_called()

    async def test_target_not_running(self, monkeypatch):
        monkeypatch.setattr(
            send_mod, "resolve_or_error", lambda c, **_: (_gctx(), None)
        )
        target = _FakeCreature(is_running=False)
        monkeypatch.setattr(
            send_mod, "resolve_target_or_error", lambda g, n: (target, None)
        )
        r = await send_mod.GroupSendTool()._execute({"to": "t", "message": "m"})
        assert "is not running" in r.error

    async def test_non_privileged_to_non_privileged_rejected(self, monkeypatch):
        gctx = _gctx(
            caller=_FakeCreature(cid="caller", name="worker", is_privileged=False)
        )
        monkeypatch.setattr(send_mod, "resolve_or_error", lambda c, **_: (gctx, None))
        target = _FakeCreature(is_privileged=False)
        monkeypatch.setattr(
            send_mod, "resolve_target_or_error", lambda g, n: (target, None)
        )
        r = await send_mod.GroupSendTool()._execute({"to": "t", "message": "m"})
        assert "non-privileged" in r.error

    async def test_delivery_success(self, monkeypatch):
        gctx = _gctx()
        monkeypatch.setattr(send_mod, "resolve_or_error", lambda c, **_: (gctx, None))
        target = _FakeCreature(name="bob")
        monkeypatch.setattr(
            send_mod, "resolve_target_or_error", lambda g, n: (target, None)
        )
        r = await send_mod.GroupSendTool()._execute({"to": "bob", "message": "hi"})
        body = _parse(r)
        assert body["delivered"] is True
        assert body["to"] == "cid"

    async def test_delivery_notifies_inbound_on_receiver(self, monkeypatch):
        # Direct sends must surface on the receiver's output bus the same
        # way an output-wire delivery does — otherwise the receiver's chat
        # tab shows a turn starting with no visible cause.
        gctx = _gctx()
        monkeypatch.setattr(send_mod, "resolve_or_error", lambda c, **_: (gctx, None))
        target = _FakeCreature(name="bob")
        activities = []
        target.agent.output_router = SimpleNamespace(
            notify_activity=lambda t, d, metadata=None: activities.append(
                (t, d, metadata)
            )
        )
        monkeypatch.setattr(
            send_mod, "resolve_target_or_error", lambda g, n: (target, None)
        )
        r = await send_mod.GroupSendTool()._execute({"to": "bob", "message": "hi"})
        assert _parse(r)["delivered"] is True
        assert [t for t, _, _ in activities] == ["wire_inbound"]
        _, detail, meta = activities[0]
        assert detail == "Inbound from root"
        assert meta["from"] == "root"
        assert meta["to"] == "bob"
        assert meta["source_event_type"] == "group_send"
        assert meta["content_preview"] == "hi"
        assert meta["source_turn_index"] == 0
        assert "turn_index" not in meta
        await asyncio.sleep(0.01)
        target.agent._process_event.assert_awaited()


# ─── send_channel ────────────────────────────────────────────


class TestSendChannel:
    async def test_missing_fields(self, monkeypatch):
        gctx = _gctx()
        monkeypatch.setattr(send_mod, "resolve_or_error", lambda c, **_: (gctx, None))
        r = await send_mod.SendChannelTool()._execute({"channel": "", "message": None})
        assert "are required" in r.error

    async def test_channel_missing(self, monkeypatch):
        gctx = _gctx(graph=_FakeGraph(channels={}))
        monkeypatch.setattr(send_mod, "resolve_or_error", lambda c, **_: (gctx, None))
        r = await send_mod.SendChannelTool()._execute(
            {"channel": "ghost", "message": "m"}
        )
        assert "channel 'ghost' does not exist" in r.error
        assert "group_channel(action='create', channel='ghost')" in r.error
        assert "group_send(to=" in r.error

    async def test_not_wired_privileged_self_wire_hint(self, monkeypatch):
        gctx = _gctx(
            graph=_FakeGraph(
                channels={"chat": _FakeChannelInfo()}, send_edges={"caller": set()}
            )
        )
        monkeypatch.setattr(send_mod, "resolve_or_error", lambda c, **_: (gctx, None))
        r = await send_mod.SendChannelTool()._execute(
            {"channel": "chat", "message": "m"}
        )
        assert "Join it with group_channel(action='wire', channel='chat'" in r.error

    async def test_not_wired_on_a_closed_channel_names_whom_to_ask(self, monkeypatch):
        gctx = _gctx(
            caller=_FakeCreature(cid="caller", name="worker", is_privileged=False),
            graph=_FakeGraph(
                channels={"chat": _FakeChannelInfo(closed=True)},
                send_edges={"caller": set()},
            ),
        )
        monkeypatch.setattr(send_mod, "resolve_or_error", lambda c, **_: (gctx, None))
        r = await send_mod.SendChannelTool()._execute(
            {"channel": "chat", "message": "m"}
        )
        assert "Channel `chat` is closed. Ask a privileged creature" in r.error

    async def test_no_registry(self, monkeypatch):
        gctx = _gctx(
            graph=_FakeGraph(
                channels={"chat": _FakeChannelInfo()},
                send_edges={"caller": {"chat"}},
            )
        )
        monkeypatch.setattr(send_mod, "resolve_or_error", lambda c, **_: (gctx, None))
        r = await send_mod.SendChannelTool()._execute(
            {"channel": "chat", "message": "m"}
        )
        assert "no live channel" in r.error

    async def test_channel_not_registered(self, monkeypatch):
        gctx = _gctx(
            graph=_FakeGraph(
                channels={"chat": _FakeChannelInfo()},
                send_edges={"caller": {"chat"}},
            )
        )
        gctx.engine._environments["g1"] = SimpleNamespace(
            shared_channels=SimpleNamespace(get=lambda n: None)
        )
        monkeypatch.setattr(send_mod, "resolve_or_error", lambda c, **_: (gctx, None))
        r = await send_mod.SendChannelTool()._execute(
            {"channel": "chat", "message": "m"}
        )
        assert "not registered live" in r.error

    async def test_send_success(self, monkeypatch):
        gctx = _gctx(
            graph=_FakeGraph(
                channels={"chat": _FakeChannelInfo()},
                send_edges={"caller": {"chat"}},
            )
        )
        fake_ch = SimpleNamespace(send=AsyncMock())
        gctx.engine._environments["g1"] = SimpleNamespace(
            shared_channels=SimpleNamespace(get=lambda n: fake_ch)
        )
        monkeypatch.setattr(send_mod, "resolve_or_error", lambda c, **_: (gctx, None))
        r = await send_mod.SendChannelTool()._execute(
            {"channel": "chat", "message": "m", "metadata": {"k": 1}}
        )
        body = _parse(r)
        assert body["channel"] == "chat"
        fake_ch.send.assert_awaited_once()
