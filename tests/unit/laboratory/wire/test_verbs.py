"""``Channel`` and ``Topic`` between two workers of one host."""

import asyncio

import pytest

from kohakuterrarium.laboratory import AckTimeoutError, Channel, Topic
from kohakuterrarium.laboratory._internal.client import ClientConnector
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.transport.inproc import InProcTransport
from kohakuterrarium.laboratory.config import ClientConfig, HostConfig
from tests.helpers.waiting import wait_until


@pytest.fixture
async def lab():
    """A host and two workers."""
    InProcTransport._clear_registry()
    host = HostEngine(
        HostConfig(bind_host="vb", bind_port=1, token="t"), InProcTransport()
    )
    await host.start()
    workers = []
    for name in ("w1", "w2"):
        config = ClientConfig(client_name=name, host_url="vb:1", token="t")
        workers.append(ClientConnector(config, InProcTransport()))
        await workers[-1].start()
    yield host, *workers
    for worker in workers:
        await worker.stop()
    await host.stop()
    InProcTransport._clear_registry()


async def _next(endpoint):
    return await asyncio.wait_for(endpoint.recv(), 30)


async def _subscribed(host, name, *endpoints):
    for one in endpoints:
        await one.subscribe()
    await wait_until(lambda: len(host.addressing.listeners(name)) == len(endpoints))


async def test_a_channel_gives_each_message_to_one_listener_in_turn(lab):
    host, w1, w2 = lab
    ears = Channel("work", w1), Channel("work", w2)
    await _subscribed(host, "work", *ears)
    mouth = Channel("work", w1)
    for number in b"1234":
        await mouth.send(bytes([number]), ack=True, timeout=10)
    assert [await _next(ears[0]), await _next(ears[0])] == [b"1", b"3"]
    assert [await _next(ears[1]), await _next(ears[1])] == [b"2", b"4"]


async def test_without_a_listener_nobody_confirms(lab):
    host, w1, w2 = lab
    ear = Channel("work", w2)
    await _subscribed(host, "work", ear)
    await ear.unsubscribe()
    await wait_until(lambda: not host.addressing.listeners("work"))
    with pytest.raises(AckTimeoutError):
        await Channel("work", w1).send(b"x", ack=True, timeout=0.05)


async def test_a_topic_reaches_everybody_who_listens_to_it(lab):
    host, w1, w2 = lab
    news = Topic("news", w1), Topic("news", w2)
    other = Topic("other", w2)
    # A listener that left without a word does not keep it from the others.
    host.addressing.register_listener("news", "gone")
    await news[0].subscribe()
    await news[1].subscribe()
    await _subscribed(host, "other", other)
    await news[0].publish(b"one")
    await Topic("other", w1).publish(b"two")
    assert [await _next(one) for one in news] == [b"one", b"one"]
    assert await _next(other) == b"two"
