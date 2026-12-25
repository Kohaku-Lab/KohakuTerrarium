"""One message that takes longer to arrive than a silent machine is waited for."""

import asyncio
import os
import time

import pytest

from kohakuterrarium.laboratory._internal.transport import ws
from tests.helpers.machines.lab_sockets import Heard, Wire, join, laboratory

pytestmark = pytest.mark.timeout(60)


@pytest.fixture(autouse=True)
def quick_signs(monkeypatch):
    monkeypatch.setattr(ws, "PING_SECONDS", 0.3, raising=False)
    monkeypatch.setattr(ws, "SILENCE_SECONDS", 1.2, raising=False)


async def test_a_machine_stays_while_a_long_message_of_it_arrives():
    text = os.urandom(20_000).hex()
    async with laboratory(beat=0.3, lost_after=1.0) as (host,), Wire(host) as wire:
        lost = []
        host.on_node_disconnect(lost.append)
        wire.pace = (1_000, 0.1)
        w1 = await join(host, "w1", over=wire)
        w1.on_node_disconnect(lost.append)
        long_word = Heard(w1, "long.word", {"text": text})
        try:
            began = time.monotonic()
            answer = await host.request(
                to_node="w1", namespace="long.word", type="say", timeout=30
            )
            assert time.monotonic() - began > 1.6
            assert answer == {"text": text}
            assert len(long_word.messages) == 1
            assert lost == []
        finally:
            await w1.stop()


async def test_a_machine_stays_while_a_long_message_for_it_travels():
    text = os.urandom(20_000).hex()
    async with laboratory(beat=0.3, lost_after=1.0) as (host,), Wire(host) as wire:
        lost = []
        host.on_node_disconnect(lost.append)
        wire.pace = (1_000, 0.1)
        w1 = await join(host, "w1", over=wire)
        w1.on_node_disconnect(lost.append)
        long_word = Heard(w1, "long.word")
        try:
            body = {"text": text}
            await host.request(
                to_node="w1", namespace="long.word", type="hear", body=body, timeout=30
            )
            assert [message.body for message in long_word.messages] == [body]
            assert lost == []
        finally:
            await w1.stop()


async def test_a_worker_notices_that_its_line_is_dead():
    async with laboratory(beat=0.3, lost_after=1.0) as (host,), Wire(host) as wire:
        w1 = await join(host, "w1", over=wire)
        gone = asyncio.Event()
        w1.on_node_disconnect(lambda _node: gone.set())
        try:
            # Quiet, but alive: the pings are enough.
            await asyncio.sleep(2)
            assert not gone.is_set()
            wire.go_dead()
            await asyncio.wait_for(gone.wait(), 5)
        finally:
            await w1.stop()
