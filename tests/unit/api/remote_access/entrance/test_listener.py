"""The entrance's own socket: free port, real connections, and a stop that is one."""

import asyncio
import socket

import httpx
import pytest
import websockets

from kohakuterrarium.api.remote_access.entrance.address import Address
from kohakuterrarium.api.remote_access.entrance.listener import Listener
from kohakuterrarium.utils.network.host_api import ports

from tests.helpers.network.entrance import Entrance


async def _app(scope, receive, send):
    """A socket that stays open, and a small page."""
    if scope["type"] == "websocket":
        await receive()
        await send({"type": "websocket.accept"})
        while (await receive())["type"] != "websocket.disconnect":
            pass
        return
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"kt"})


@pytest.fixture
async def served(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    entrance = Entrance(_app, tmp_path)
    listener = Listener(entrance.gate, "127.0.0.1", 0)
    entrance.gate.address = Address(f"http://127.0.0.1:{listener.port}", "home")
    await listener.start()
    yield entrance, listener
    await listener.stop()


async def test_removing_a_device_and_stopping_end_what_is_open(served):
    entrance, listener = served
    here = f"127.0.0.1:{listener.port}"
    assert listener.port in ports()
    phone, tablet = entrance.pair("phone"), entrance.pair("tablet")
    async with httpx.AsyncClient(base_url=f"http://{here}", trust_env=False) as web:
        assert (await web.get("/")).status_code == 401
        assert (await web.get("/", headers=phone)).text == "kt"
    with pytest.raises(websockets.InvalidStatus) as refused:
        await websockets.connect(f"ws://{here}/ws/x", proxy=None)
    assert refused.value.response.status_code == 401

    options = {"proxy": None}
    first = await websockets.connect(
        f"ws://{here}/ws/x", additional_headers=phone, **options
    )
    second = await websockets.connect(
        f"ws://{here}/ws/x", additional_headers=tablet, **options
    )
    await entrance.connections.end(entrance.devices.all()[0].id)
    await asyncio.wait_for(first.wait_closed(), 30)
    assert first.close_code == 4401 and second.close_code is None

    await asyncio.wait_for(listener.stop(), 10)
    await asyncio.wait_for(second.wait_closed(), 30)
    assert not listener.running and listener.port not in ports()
    with pytest.raises(OSError):
        await asyncio.open_connection("127.0.0.1", listener.port)


async def test_a_taken_port_is_left_to_its_owner(tmp_path):
    with socket.create_server(("127.0.0.1", 0)) as other:
        taken = other.getsockname()[1]
        listener = Listener(Entrance(_app, tmp_path).gate, "127.0.0.1", taken)
        assert listener.port not in (0, taken)
        await listener.stop()


async def test_of_two_that_open_at_once_each_has_a_port(tmp_path):
    with socket.create_server(("127.0.0.1", 0)) as other:
        port = other.getsockname()[1]
    gates = [Entrance(_app, tmp_path / name).gate for name in "ab"]
    both = [Listener(gate, "127.0.0.1", port) for gate in gates]
    for one in both:
        await one.start()
    assert len({one.port for one in both}) == 2
    for one in both:
        await one.stop()
