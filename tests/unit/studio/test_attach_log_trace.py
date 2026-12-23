"""Unit tests for the attach log + trace WS endpoints (with fake WS)."""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

from fastapi import WebSocketDisconnect

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.studio.attach import log as log_mod
from kohakuterrarium.studio.attach import trace as trace_mod
from kohakuterrarium.studio.node.attach.events import find_store, is_of_agent
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from tests.helpers.waiting import wait_until


class _FakeWebSocket:
    """Minimal WebSocket stand-in supporting send_json/accept/close."""

    def __init__(self, raise_disconnect_after=None):
        self.sent = []
        self.accepted = False
        self.closed = False
        self.close_code = None
        self._raise_after = raise_disconnect_after
        self._count = 0

    async def accept(self):
        self.accepted = True

    async def send_json(self, data):
        self._count += 1
        if self._raise_after is not None and self._count > self._raise_after:
            raise WebSocketDisconnect()
        self.sent.append(data)

    async def receive_json(self):
        await asyncio.Event().wait()

    async def close(self, code=None):
        self.closed = True
        self.close_code = code


# ── log.run_log_attach ──────────────────────────────────────


class TestRunLogAttach:
    async def test_no_log_file_closes(self, monkeypatch):
        monkeypatch.setattr(log_mod, "current_log_path", lambda: None)
        ws = _FakeWebSocket()
        await log_mod.run_log_attach(ws)
        assert ws.accepted
        assert ws.closed
        assert any(s["type"] == "error" for s in ws.sent)

    async def test_tail_file_runs(self, monkeypatch, tmp_path):
        log_file = tmp_path / "log.txt"
        log_file.write_text("[12:34:56] [mod] [INFO] hello\n")
        monkeypatch.setattr(log_mod, "current_log_path", lambda: log_file)

        async def _instant_tail(path, ws):
            return  # Skip the infinite poll loop.

        monkeypatch.setattr(log_mod, "_tail_file", _instant_tail)
        ws = _FakeWebSocket()
        await log_mod.run_log_attach(ws)
        # meta frame sent.
        assert any(s["type"] == "meta" for s in ws.sent)

    async def test_disconnect_swallowed(self, monkeypatch, tmp_path):
        log_file = tmp_path / "log.txt"
        log_file.write_text("x")
        monkeypatch.setattr(log_mod, "current_log_path", lambda: log_file)

        async def _disconnect(path, ws):
            raise WebSocketDisconnect()

        monkeypatch.setattr(log_mod, "_tail_file", _disconnect)
        ws = _FakeWebSocket()
        await log_mod.run_log_attach(ws)
        # No re-raise — handler returned cleanly.

    async def test_exception_logs_and_closes(self, monkeypatch, tmp_path):
        log_file = tmp_path / "log.txt"
        log_file.write_text("x")
        monkeypatch.setattr(log_mod, "current_log_path", lambda: log_file)

        async def _boom(path, ws):
            raise RuntimeError("bad")

        monkeypatch.setattr(log_mod, "_tail_file", _boom)
        ws = _FakeWebSocket()
        await log_mod.run_log_attach(ws)
        # Error frame sent + closed.
        assert any(s["type"] == "error" for s in ws.sent[1:])


# ── log._tail_file ──────────────────────────────────────────


class TestTailFile:
    async def test_missing_file_sends_error(self, tmp_path):
        ws = _FakeWebSocket()
        # Patch wait time so this test runs fast.
        await log_mod._tail_file(tmp_path / "ghost", ws)
        assert any("not found" in s.get("text", "") for s in ws.sent)

    async def test_reads_seed_lines_then_polls(self, tmp_path):
        log_file = tmp_path / "live.log"
        log_file.write_text(
            "[12:00:01] [mod] [INFO] seed1\n" "[12:00:02] [mod] [INFO] seed2\n"
        )
        ws = _FakeWebSocket(raise_disconnect_after=1)
        try:
            await log_mod._tail_file(log_file, ws)
        except WebSocketDisconnect:
            pass
        # First lines flushed before disconnect.
        assert ws.sent
        assert ws.sent[0]["type"] == "line"


# ── trace.run_trace_attach ──────────────────────────────────


@asynccontextmanager
async def _live_session(tmp_path):
    """A service with one session of two creatures, and its open file."""
    engine = Terrarium(session_dir=str(tmp_path))
    try:
        alice = await engine.add_creature(AgentConfig(name="alice"))
        store = engine._session_stores[alice.graph_id]
        yield LocalTerrariumService(engine), alice.graph_id, store
    finally:
        await engine.shutdown()


async def _watch(service, name, agent=None, frames=1, ws=None):
    """Attach until ``frames`` came; gives the socket and the task."""
    ws = ws or _FakeWebSocket(raise_disconnect_after=frames)
    task = asyncio.create_task(trace_mod.run_trace_attach(ws, service, name, agent))
    await wait_until(lambda: ws.sent or task.done())
    return ws, task


class TestRunTraceAttach:
    async def test_a_session_that_does_not_run_is_refused(self, tmp_path):
        async with _live_session(tmp_path) as (service, _sid, _store):
            ws, task = await _watch(service, "ghost", frames=5)
            await asyncio.wait_for(task, 5)
        assert (ws.sent[0]["type"], ws.sent[0]["reason"]) == ("error", "not_live")
        assert ws.close_code == 1011

    async def test_new_events_of_one_creature_reach_the_viewer(self, tmp_path):
        async with _live_session(tmp_path) as (service, sid, store):
            before = len(store._event_subscribers)
            ws, task = await _watch(service, sid, "alice", frames=100)
            assert ws.sent[0] == {
                "type": "subscribed",
                "session_name": sid,
                "agent": "alice",
            }
            for who, n in (("alice", 1), ("bob", 2), ("alice:attached:bob", 3)):
                store.append_event(who, "note", {"n": n})

            def notes():
                return [f for f in ws.sent[1:] if "n" in f["event"]]

            await wait_until(lambda: len(notes()) == 2)
            assert [frame["event"]["n"] for frame in notes()] == [1, 3]
            assert notes()[0]["key"].startswith("alice:e")
            # The client that left is noticed at the next event, and unsubscribed.
            ws._raise_after = 0
            store.append_event("alice", "note", {"n": 4})
            await asyncio.wait_for(task, 5)
            assert len(store._event_subscribers) == before

    async def test_a_saved_name_finds_the_session_too(self, tmp_path):
        async with _live_session(tmp_path) as (service, _sid, store):
            name = Path(store.path).name.split(".kohakutr")[0]
            ws, task = await _watch(service, name)
            assert ws.sent[0]["type"] == "subscribed"
            store.append_event("alice", "note", {})
            await asyncio.wait_for(task, 5)

    async def test_a_socket_that_breaks_twice_raises_nothing(self, tmp_path):
        class _Broken(_FakeWebSocket):
            async def send_json(self, data):
                self.sent.append(data)
                raise RuntimeError("send exploded")

            async def close(self, code=None, reason=None):
                raise RuntimeError("close exploded too")

        async with _live_session(tmp_path) as (service, sid, _store):
            _ws, task = await _watch(service, sid, ws=_Broken())
            await asyncio.wait_for(task, 5)


class TestFindStore:
    """The address carries the graph id, or the name of the saved session."""

    def test_the_graph_id_goes_before_the_name_of_the_file(self):
        store = SimpleNamespace(path="C:/sessions/alice_12345678.kohakutr")
        other = SimpleNamespace(path="C:/sessions/graph_abc.kohakutr")
        stores = {"graph_x": other, "graph_abc": store}
        assert find_store("graph_abc", stores) is store
        assert find_store("alice_12345678", stores) is store
        assert find_store("alice", stores) is None
        assert find_store("anything", {}) is None

    def test_every_form_of_a_file_name(self):
        for name in ("s.kohakutr", "s.kt", "s.kohakutr.v2"):
            store = SimpleNamespace(path=f"/p/{name}")
            assert find_store("s", {"none": None, "g": store}) is store

    def test_a_key_belongs_to_a_creature_and_to_whom_it_is_attached(self):
        assert is_of_agent("alice:e0", "alice")
        assert is_of_agent("alice:attached:bob:e3", "alice")
        assert not is_of_agent("alicia:e0", "alice")
        assert not is_of_agent("noseparator", "alice")
