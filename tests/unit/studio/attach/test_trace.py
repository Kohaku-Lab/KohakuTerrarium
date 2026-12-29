"""New events of a running session, as they come."""

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import WebSocketDisconnect

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.studio.attach import trace as trace_mod
from kohakuterrarium.studio.node.attach.events import find_store
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from tests.helpers.waiting import wait_until


class _Client:
    """A page that leaves after so many frames."""

    def __init__(self, frames, error=WebSocketDisconnect):
        self.frames, self.sent, self.close_code = frames, [], None
        self.error = error

    async def accept(self):
        pass

    async def send_text(self, text):
        await self.send_json(json.loads(text))

    async def send_json(self, frame):
        if len(self.sent) >= self.frames:
            raise self.error()
        self.sent.append(frame)

    async def receive_json(self):
        await asyncio.Event().wait()

    async def close(self, code=None):
        self.close_code = code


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


async def _watch(service, name, agent=None, frames=1):
    """Attach until ``frames`` came; gives the socket and the task."""
    ws = _Client(frames)
    task = asyncio.create_task(trace_mod.run_trace_attach(ws, service, name, agent))
    await wait_until(lambda: ws.sent or task.done())
    return ws, task


class TestRunTraceAttach:
    async def test_a_session_that_does_not_run_is_refused(self, tmp_path):
        async with _live_session(tmp_path) as (service, _sid, _store):
            ws, task = await _watch(service, "ghost", frames=5)
            await asyncio.wait_for(task, 30)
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
            for who, n in (
                ("alice", 1),
                ("bob", 2),
                ("alice2", 2),
                ("alice:attached:bob", 3),
            ):
                store.append_event(who, "note", {"n": n})

            def notes():
                return [f for f in ws.sent[1:] if "n" in f["event"]]

            await wait_until(lambda: len(notes()) >= 2)
            assert [frame["event"]["n"] for frame in notes()] == [1, 3]
            assert notes()[0]["key"].startswith("alice:e")
            # The client that left is noticed at the next event, and unsubscribed.
            ws.frames = 0
            store.append_event("alice", "note", {"n": 4})
            await asyncio.wait_for(task, 30)
            assert len(store._event_subscribers) == before

    @pytest.mark.parametrize("error", [WebSocketDisconnect, RuntimeError])
    async def test_who_is_gone_before_the_first_word_is_forgotten(
        self, tmp_path, error
    ):
        async with _live_session(tmp_path) as (service, sid, store):
            before = len(store._event_subscribers)
            ws = _Client(0, error)
            await asyncio.wait_for(
                trace_mod.run_trace_attach(ws, service, sid, None), 30
            )
            assert len(store._event_subscribers) == before

    def test_a_name_means_one_session(self):
        """The file of another one may be called as this graph; a part names nobody."""
        other = SimpleNamespace(path="/s/graph_abc.kohakutr")
        store = SimpleNamespace(path="/s/alice_1234.kohakutr")
        live = {"graph_x": other, "graph_abc": store}
        asked = ("graph_abc", "alice_1234", "graph_x", "alice")
        found = [find_store(name, live) for name in asked]
        assert found == [store, store, other, None]

    async def test_a_saved_name_finds_the_session_too(self, tmp_path):
        async with _live_session(tmp_path) as (service, _sid, store):
            name = Path(store.path).name.split(".kohakutr")[0]
            ws, task = await _watch(service, name)
            assert ws.sent[0]["type"] == "subscribed"
            store.append_event("alice", "note", {})
            await asyncio.wait_for(task, 30)
