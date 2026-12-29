"""Removing a device ends what it has open, whatever the handler does."""

import asyncio

import pytest

from kohakuterrarium.api.remote_access.entrance.connections import (
    ADDRESS_CLOSED,
    DEVICE_REMOVED,
    ENTRANCE_CLOSED,
    Connections,
)
from tests.helpers.waiting import wait_until


class _Peer:
    """The network side of one connection."""

    def __init__(self) -> None:
        self.incoming: asyncio.Queue = asyncio.Queue()
        self.sent: list[dict] = []

    async def receive(self):
        return await self.incoming.get()

    async def send(self, message):
        self.sent.append(message)


async def _open(connections, device, app, kind="websocket", at="home"):
    peer = _Peer()
    task = asyncio.create_task(
        connections.run(device, app, {"type": kind}, peer.receive, peer.send, at)
    )
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    return peer, task


async def test_the_sockets_of_a_removed_device_close_and_others_stay():
    changes = []
    connections = Connections(lambda: changes.append(1))
    heard = {}

    async def listen(name, receive):
        while (message := await receive())["type"] != "websocket.disconnect":
            heard.setdefault(name, []).append(message["text"])
        heard.setdefault(name, []).append(message["code"])

    def app(name):
        async def run(scope, receive, send):
            await listen(name, receive)

        return run

    phone, phone_task = await _open(connections, "phone", app("phone"))
    tablet, tablet_task = await _open(connections, "tablet", app("tablet"))
    assert connections.connected == {"phone", "tablet"} and len(changes) == 2
    phone.incoming.put_nowait({"type": "websocket.receive", "text": "hello"})
    await wait_until(lambda: heard.get("phone") == ["hello"])

    await connections.end("phone")
    await asyncio.wait_for(phone_task, 30)
    assert heard["phone"] == ["hello", DEVICE_REMOVED]
    assert phone.sent == [{"type": "websocket.close", "code": 4401}]
    assert connections.connected == {"tablet"} and len(changes) == 3
    tablet.incoming.put_nowait({"type": "websocket.receive", "text": "still"})
    tablet.incoming.put_nowait({"type": "websocket.disconnect", "code": 1000})
    await asyncio.wait_for(tablet_task, 30)
    assert heard["tablet"] == ["still", 1000] and tablet.sent == []
    assert connections.connected == set()


async def test_a_device_that_another_server_removed_loses_its_socket():
    allowed, heard = ["phone", "tablet"], []
    faults = [OSError("held"), ValueError("half written")]

    def read():
        if faults:
            raise faults.pop()
        return list(allowed)

    connections = Connections(lambda: None, read, look=0.01)

    async def listen(scope, receive, send):
        heard.append((await receive())["code"])

    async def call(scope, receive, send):
        heard.append((await receive())["type"])

    phone, phone_task = await _open(connections, "phone", listen)
    tablet, tablet_task = await _open(connections, "tablet", listen)
    allowed.remove("phone")
    await asyncio.wait_for(phone_task, 30)
    assert phone.sent == [{"type": "websocket.close", "code": DEVICE_REMOVED}]
    assert connections.connected == {"tablet"} and tablet.sent == []
    # An agent outside KT is no device: it stays until its address closes.
    _, agent = await _open(connections, None, call, "http")
    # One that comes after everybody left is looked after too.
    allowed.remove("tablet")
    await asyncio.wait_for(tablet_task, 30)
    _, late = await _open(connections, "phone", listen)
    await asyncio.wait_for(late, 30)
    assert heard == [DEVICE_REMOVED] * 3 and not agent.done()
    await connections.end_all(ADDRESS_CLOSED, "home")
    await asyncio.wait_for(agent, 30)
    assert heard[3:] == ["http.disconnect"]


@pytest.mark.parametrize("code", [ENTRANCE_CLOSED, ADDRESS_CLOSED])
async def test_closing_an_address_ends_every_socket_that_came_in_by_it(code):
    connections = Connections(lambda: None)
    codes = []

    async def listen(scope, receive, send):
        codes.append((await receive())["code"])

    peers = [await _open(connections, name, listen) for name in ("phone", "tablet")]
    there, stays = await _open(connections, "phone", listen, at="away")
    assert await connections.end_all(code, "home")
    for peer, task in peers:
        await asyncio.wait_for(task, 30)
        assert peer.sent == [{"type": "websocket.close", "code": code}]
    assert codes == [code, code] and connections.connected == {"phone"}
    assert not await connections.end_all(code, "home") and not there.sent
    assert await connections.end_all(code, "away")
    await asyncio.wait_for(stays, 10)
    assert connections.connected == set()


async def test_a_stream_of_a_removed_device_sends_nothing_more():
    connections = Connections(lambda: None)
    go = asyncio.Event()

    async def stream(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await go.wait()
        await send({"type": "http.response.body", "body": b"secret"})

    peer, task = await _open(connections, "phone", stream, "http")
    assert connections.connected == set()
    await connections.end("phone")
    go.set()
    await asyncio.wait_for(task, 30)
    assert [m["type"] for m in peer.sent] == ["http.response.start"]


async def test_a_handler_that_never_looks_at_its_socket_is_ended_too():
    connections = Connections(lambda: None)
    stopped = []

    async def waits_for_news(scope, receive, send):
        try:
            await asyncio.Event().wait()
        finally:
            stopped.append(1)

    _, task = await _open(connections, "phone", waits_for_news)
    await connections.end("phone")
    await asyncio.wait_for(task, 30)
    assert stopped == [1] and connections.connected == set()

    # A server that stops its requests itself still sees them cancelled.
    _, task = await _open(connections, "phone", waits_for_news)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def test_an_error_of_a_handler_is_not_hidden():
    connections = Connections(lambda: None)

    async def broken(scope, receive, send):
        raise ValueError("bug")

    _, task = await _open(connections, "phone", broken)
    with pytest.raises(ValueError, match="bug"):
        await task
    assert connections.connected == set()
