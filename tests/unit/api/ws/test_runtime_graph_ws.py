"""The socket of the graph page: the graph first, then what happens in it."""

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from starlette.websockets import WebSocketDisconnect

from kohakuterrarium.api.ws import runtime_graph
from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.terrarium.events import EngineEvent, EventKind
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.machines.node_link import node_under_test


class _Page:
    """The browser's end of the socket."""

    def __init__(self, leaves_at=None):
        self.frames, self.left, self.leaves_at = [], False, leaves_at
        self.closed = False
        self.arrived = asyncio.Condition()
        self.reads = asyncio.Event()
        self.reads.set()
        self.gone = asyncio.Event()

    async def receive(self):
        await self.gone.wait()
        return {"type": "websocket.disconnect"}

    async def accept(self, **_):
        pass

    async def close(self, *_, **__):
        self.closed = True

    async def send_json(self, frame):
        if frame["type"] == self.leaves_at:
            self.left = True
            raise WebSocketDisconnect()
        async with self.arrived:
            self.frames.append(frame)
            self.arrived.notify_all()
        await self.reads.wait()

    async def until(self, found):
        async with asyncio.timeout(20), self.arrived:
            await self.arrived.wait_for(lambda: any(map(found, self.frames)))


async def _team():
    return await (
        TestTerrariumBuilder()
        .with_creature("alice")
        .with_creature("bob")
        .with_channel("chat")
        .with_connection("alice", "bob", channel="chat")
        .build()
    )


def _mark(engine, name):
    """An event of the engine that a page can wait for."""
    engine._emit(EngineEvent(kind=EventKind.CREATURE_STARTED, creature_id=name))


async def _listening(engine, page):
    """The page gets the events of ``engine`` from now on."""
    async with asyncio.timeout(20):
        while not any(f.get("creature_id") == "ready" for f in page.frames):
            _mark(engine, "ready")
            await asyncio.sleep(0.01)


async def _say(engine, text):
    graph = engine.get_creature("alice").graph_id
    channel = engine._environments[graph].shared_channels.get("chat")
    await channel.send(ChannelMessage(sender="alice", content=text))


@pytest.mark.parametrize("way", ["local", "cluster"])
async def test_a_page_gets_the_graph_and_every_message_once(way):
    engine, page = await _team(), _Page()
    async with node_under_test(engine, way) as node:
        task = asyncio.create_task(
            runtime_graph.runtime_graph_stream(page, node.service)
        )
        await _listening(engine, page)
        await _say(engine, "hi\nthere")
        _mark(engine, "after")
        await page.until(lambda f: f.get("creature_id") == "after")
        task.cancel()
        await asyncio.wait({task})
    first, second = page.frames[:2]
    assert (first["type"], second["type"]) == ("subscribed", "snapshot")
    # The page drops events that are older than the graph it has.
    assert first["version"] == second["snapshot"]["version"]
    said = [f for f in page.frames if f["type"] == "channel_message"]
    assert [(f["channel"], f["sender"], f["content_preview"]) for f in said] == [
        ("chat", "alice", "hi there")
    ]
    assert said[0]["version"] >= first["version"]


async def test_a_page_that_leaves_ends_its_socket_though_nothing_happens():
    engine, page = await _team(), _Page()
    async with node_under_test(engine, "local") as node:
        task = asyncio.create_task(
            runtime_graph.runtime_graph_stream(page, node.service)
        )
        await page.until(lambda f: f["type"] == "snapshot")
        page.gone.set()
        await asyncio.wait_for(task, 10)


async def test_a_page_that_reads_slowly_loses_events_and_stops_nobody(monkeypatch):
    queue = asyncio.Queue
    engine, page = await _team(), _Page()
    async with node_under_test(engine, "local") as node:
        with monkeypatch.context() as patch:
            patch.setattr(
                runtime_graph.asyncio,
                "Queue",
                lambda maxsize=0: queue(maxsize=1 if maxsize else 0),
            )
            task = asyncio.create_task(
                runtime_graph.runtime_graph_stream(page, node.service)
            )
            await _listening(engine, page)
        page.reads.clear()
        for number in range(20):
            await asyncio.wait_for(_say(engine, str(number)), 10)
            await asyncio.sleep(0)
        page.reads.set()
        async with asyncio.timeout(20):
            while not any(f.get("creature_id") == "after" for f in page.frames):
                _mark(engine, "after")
                await asyncio.sleep(0.01)
        said = [f for f in page.frames if f["type"] == "channel_message"]
        assert len(said) < 20 and not task.done()
        task.cancel()
        await asyncio.wait({task})


async def test_a_page_that_left_ends_the_socket_quietly():
    engine, page = await _team(), _Page(leaves_at="creature_started")
    async with node_under_test(engine, "local") as node:
        task = asyncio.create_task(
            runtime_graph.runtime_graph_stream(page, node.service)
        )
        async with asyncio.timeout(20):
            while not page.left:
                _mark(engine, "any")
                await asyncio.sleep(0.01)
            await task
    assert [f["type"] for f in page.frames] == ["subscribed", "snapshot"]


async def test_a_graph_that_cannot_be_read_is_told_and_closes():
    async def snapshot():
        raise RuntimeError("no graph today")

    page = _Page()
    await runtime_graph.runtime_graph_stream(
        page, SimpleNamespace(runtime_graph_snapshot=snapshot)
    )
    assert page.frames == [{"type": "error", "message": "no graph today"}]
    assert page.closed


class _Odd:
    def __str__(self):
        return "odd"


@pytest.mark.parametrize(
    "content, sent, preview",
    [
        ("hi\nthere", "hi\nthere", "hi there"),
        ("x" * 300, "x" * 300, "x" * 159 + "…"),
        ({"k": "v"}, {"k": "v"}, '{"k": "v"}'),
        (_Odd(), "odd", "odd"),
    ],
)
def test_the_frame_of_a_message_can_always_be_sent(content, sent, preview):
    said = {
        "sender": "alice",
        "sender_id": "alice_1",
        "message_id": "m1",
        "reply_to": "m0",
        "quote": {"sender": "human", "sender_id": None, "text": "hello?"},
    }
    when = datetime(2026, 1, 1, tzinfo=timezone.utc)
    frame = runtime_graph._channel_message(
        SimpleNamespace(
            graph_id="g1",
            channel="chat",
            payload={**said, "content": content, "timestamp": when},
        )
    )
    assert frame.pop("version") > 0
    assert frame == {
        **said,
        "type": "channel_message",
        "graph_id": "g1",
        "channel": "chat",
        "content": sent,
        "content_preview": preview,
        "timestamp": "2026-01-01T00:00:00+00:00",
    }
