"""What somebody on the internet reaches at an address that is open for machines."""

import asyncio

import httpx
import pytest
from starlette.responses import JSONResponse
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.remote_access.manager import RemoteAccess
from kohakuterrarium.laboratory._internal.envelope import Envelope
from kohakuterrarium.laboratory._internal.protocol import (
    HelloPayload,
    build_hello,
    parse_reject,
)
from kohakuterrarium.laboratory.pairing.address import START, WAIT, line_of
from kohakuterrarium.laboratory.pairing.keys import new_key, public_of
from tests.helpers.network.kt.tunnel import Way
from tests.helpers.network.served_routes import served_routes
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(120)

SOCKET = {
    "Connection": "Upgrade",
    "Upgrade": "websocket",
    "Sec-WebSocket-Version": "13",
    "Sec-WebSocket-Key": "a3Qtb3V0c2lkZS1jaGVjaw==",
}


@pytest.fixture
async def remote(monkeypatch, tmp_path):
    """The switch in front of a KT that notes in ``reached`` what got through."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    reached = []

    async def kt(scope, receive, send):
        reached.append(scope["path"])
        await JSONResponse({})(scope, receive, send)

    remote = RemoteAccess(kt, ways=[Way("cloudflare_quick", 0)])
    remote.reached = reached
    yield remote
    await remote.shut_down()


async def _open(remote) -> str:
    """Let machines in, and nobody else."""
    await remote.open("cloudflare_quick", remote.machines)
    await wait_until(lambda: remote.machines.state == "open", what="the address")
    return remote.machines.origin


async def test_there_is_no_kt_where_only_machines_come_in(remote):
    """Neither for a stranger nor for the user's own phone."""
    origin = await _open(remote)
    _, cookie = remote.devices.add("iPhone", origin)
    phone = {"Cookie": f"kt_device={cookie}"}
    served = [*served_routes(create_app()), ("GET", "/"), ("GET", "/pair")]
    served += [("GET", "/hand/anything"), ("POST", "/pair/start"), ("GET", "/agents/x")]
    answered = []
    async with httpx.AsyncClient(base_url=origin, trust_env=False) as someone:
        for method, path in served:
            kind, more = ("GET", SOCKET) if method == "WS" else (method, {})
            for who in ({}, phone):
                asked = {**who, **more, "Accept": "text/html"}
                async with someone.stream(kind, path, headers=asked) as answer:
                    if answer.status_code != 401:
                        answered.append((method, path, answer.status_code))
    assert answered == [] and remote.reached == []


async def test_an_address_for_phones_lets_no_machine_pair_or_come_in(remote):
    await remote.open("cloudflare_quick")
    await wait_until(lambda: remote.status()["state"] == "open", what="the address")
    origin = remote.status()["address"]
    async with httpx.AsyncClient(base_url=origin, trust_env=False) as someone:
        for path in (START, WAIT):
            assert (await someone.post(path, json={})).status_code == 401
    with pytest.raises(InvalidStatus):
        await connect(line_of(origin), proxy=None)


async def test_a_code_is_not_found_by_trying(remote):
    origin = await _open(remote)
    code = remote.machines.desk.code
    body = {"code": code, "name": "desk", "key": public_of(new_key())}
    async with httpx.AsyncClient(base_url=origin, trust_env=False) as someone:

        async def bring(**changed) -> int:
            return (await someone.post(START, json={**body, **changed})).status_code

        # A website in a browser cannot try at all.
        page = {"Origin": "https://evil.example"}
        assert (await someone.post(START, json=body, headers=page)).status_code == 403
        for wrong in ("", "AAAA-AAAA", code[:-1], code + "A", "x" * 9):
            assert await bring(code=wrong) == 401
        assert await bring() == 401
        assert remote.status()["machines"]["code_voided"]

        # The next one works once, and brings nobody in before somebody allows it.
        remote.machines.new_code()
        body["code"] = remote.machines.desk.code
        started = (await someone.post(START, json=body)).json()
        assert await bring() == 401
        ticket = {"ticket": started["ticket"]}
        for made_up in ({}, {"ticket": "made-up"}):
            assert (await someone.post(WAIT, json=made_up)).json() == {"state": "gone"}
        assert (await someone.post(WAIT, json=ticket)).json() == {"state": "waiting"}
        asks = remote.status()["request"]
        assert (asks["machine"], asks["number"]) == (True, started["number"])
        remote.answer(asks["id"], False)
        assert (await someone.post(WAIT, json=ticket)).json() == {"state": "refused"}
        assert remote.status()["machines"]["machines"] == []


async def test_a_stranger_on_the_line_is_refused_and_sends_little(remote):
    """The pass code of the home network counts nothing there."""
    line = line_of(await _open(remote))
    hello = HelloPayload("1.1", "3.0", "desk", "the pass code")
    async with connect(line, proxy=None) as socket:
        await socket.send(build_hello(hello).encode())
        answer = Envelope.decode(await asyncio.wait_for(socket.recv(), 10))
        assert parse_reject(answer).reason == "auth_failed"
    async with connect(line, proxy=None) as socket:
        with pytest.raises(ConnectionClosed):
            await socket.send(b"x" * 1_000_000)
            await asyncio.wait_for(socket.recv(), 10)
