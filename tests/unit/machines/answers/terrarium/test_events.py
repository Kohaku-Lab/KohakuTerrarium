"""The words of a creature that another machine listens to, one by one."""

import asyncio

import pytest

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.machines.answers.terrarium.events import (
    TerrariumEventsAdapter,
)
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.waiting import wait_until


class _FakeLabNode:
    def __init__(self):
        self.told = []

    def register_app_extension(self, ns, handler):
        self.ask = handler

    def unregister_app_extension(self, ns):
        pass

    async def notify(self, *, to_node, namespace, type, body):
        self.told.append(body)


def _msg(type_, **body):
    return AppMessage(
        sender_node="ctrl",
        namespace="terrarium.events",
        type=type_,
        body={"stream_id": "s1", **body},
        request_id="r1",
        in_reply_to=None,
    )


SAY_HI = _msg("start_chat", creature_id="alice", message="hi")


@pytest.fixture
async def listening():
    """An engine with ``alice``, and the node that hears of it."""
    engine = await (
        TestTerrariumBuilder().with_creature("alice", responses=["hello"]).build()
    )
    node = _FakeLabNode()
    adapter = TerrariumEventsAdapter(engine, node)
    yield engine, node
    adapter.detach()
    await engine.shutdown()


async def test_who_is_not_there_is_told_before_anything_is_streamed(listening):
    _engine, node = listening
    out = await node.ask(_msg("start_chat", creature_id="ghost", message="hi"))
    assert out["error"]["kind"] == "not_found"
    # Nor is a request that a newer machine makes.
    out = await node.ask(_msg("start_dance"))
    assert out["error"]["kind"] == "unknown_type"


async def test_a_stopped_creature_is_started_and_heard_to_the_end(listening):
    engine, node = listening
    await engine.stop("alice")
    await node.ask(SAY_HI)
    await wait_until(lambda: len(node.told) >= 2, timeout=10)
    assert node.told == [
        {"stream_id": "s1", "token": "hello"},
        {"stream_id": "s1", "eof": True},
    ]
    assert engine.get_creature("alice").status == "idle"


async def test_a_turn_that_fails_is_no_end(listening):
    """Else the listener takes half an answer for a whole one."""
    engine, node = listening

    async def fails(_message):
        yield "half"
        raise RuntimeError("llm provider unreachable")

    engine.get_creature("alice").chat = fails
    await node.ask(SAY_HI)
    await wait_until(lambda: len(node.told) >= 2, timeout=10)
    half, end = node.told
    assert half["token"] == "half" and "eof" not in end
    assert end["error"]["kind"] == "engine"
    assert "llm provider unreachable" in end["error"]["message"]

    # The same for who listens to all that happens.
    async def breaks(_filter):
        raise RuntimeError("engine died")
        yield

    engine.subscribe = breaks
    node.told.clear()
    await node.ask(_msg("start_subscribe"))
    await wait_until(lambda: node.told, timeout=10)
    assert [frame["error"]["message"] for frame in node.told] == ["engine died"]


async def test_nothing_is_sent_to_who_stopped_listening(listening):
    engine, node = listening
    begun, left = asyncio.Event(), asyncio.Event()

    async def goes_on(_message):
        begun.set()
        try:
            await asyncio.Event().wait()
            yield "never"
        finally:
            left.set()

    engine.get_creature("alice").chat = goes_on
    await node.ask(SAY_HI)
    await asyncio.wait_for(begun.wait(), 10)
    assert (await node.ask(_msg("cancel_stream")))["cancelled"] is True
    await asyncio.wait_for(left.wait(), 10)
    await asyncio.sleep(0)
    assert node.told == []

    # Nor of what else happens.
    await node.ask(_msg("start_subscribe"))
    await asyncio.sleep(0)
    assert (await node.ask(_msg("cancel_stream")))["cancelled"] is True
    await engine.stop("alice")
    for _ in range(20):
        await asyncio.sleep(0)
    assert node.told == []
