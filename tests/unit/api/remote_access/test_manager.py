"""The switch with a real entrance on loopback and ways that do what a test needs."""

import asyncio
import dataclasses
import hashlib
import hmac
import json
import socket
from contextlib import suppress
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI, Request, WebSocket
from websockets.asyncio.client import connect

from kohakuterrarium.api.remote_access import manager
from kohakuterrarium.api.remote_access.manager import RemoteAccess, Timing
from kohakuterrarium.api.remote_access.ways.base import Line, WayError
from kohakuterrarium.api.remote_access.ways.home import HomeWay
from kohakuterrarium.hosting.records import write_json

QUICK = Timing(again=0.02)


class _Line(Line):
    def __init__(self, way, origin):
        super().__init__(origin, origin)
        self._way = way

    async def close(self):
        listener = self._way.listener
        self._way.log.append(("line closed", listener.running))


class _Way:
    """Leads to whatever ``target`` answers for the entrance."""

    id = "fake"
    serves = ("devices", "agents", "machines")
    experimental = True
    download = setup = None

    def __init__(self, target=None, temporary=True, reopens=False):
        self.temporary, self.reopens = temporary, reopens
        self.log = []
        self.line = self.listener = None
        self._target = target

    def missing(self):
        return None

    def guest(self):
        return None

    def listen_at(self):
        return "127.0.0.1", 0

    async def connect(self, listener):
        self.listener = listener
        self.line = _Line(self, self._target or f"http://127.0.0.1:{listener.port}")
        return self.line


def _gate_of(remote):
    """The gate behind the open address of the phones."""
    return remote._phones.main.gate


@pytest.fixture
def app():
    app = FastAPI()

    @app.get("/api/sessions/active")
    async def active():
        return ["secret"]

    return app


@pytest.fixture
async def remote_of(app, monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    made = []

    def make(way, timing=QUICK, more=(), **options):
        remote = RemoteAccess(app, ways=[way, *more], timing=timing, **options)
        made.append(remote)
        return remote

    yield make
    for remote in made:
        await remote.shut_down()


async def _until(remote, *states, seconds=5):
    async with asyncio.timeout(seconds):
        while remote.status()["state"] not in states:
            await asyncio.sleep(0.01)
    return remote.status()


async def _until_open(remote, count, seconds=5):
    async with asyncio.timeout(seconds):
        while [o["state"] for o in remote.status()["openings"]] != ["open"] * count:
            await asyncio.sleep(0.01)


async def _pair(remote, address="") -> tuple[str, dict[str, str]]:
    """Pair over the network, the way the page does it."""
    status = remote.status()
    address = address or status["address"]
    code = status["code"]["link"].partition("#pair=")[2]
    async with httpx.AsyncClient(base_url=address, trust_env=False) as phone:
        started = (await phone.post("/pair/start", json={"code": code})).json()
        asked = remote.status()["request"]
        assert asked["number"] == started["number"]
        assert remote.desk.answer(asked["id"], True)
        ticket = {"ticket": started["ticket"]}
        answer = await phone.post("/pair/wait", json=ticket)
        assert answer.json() == {"state": "allowed"}
        name, value = next(iter(phone.cookies.items()))
        return address, {"Cookie": f"{name}={value}"}


async def test_the_way_itself_says_whether_it_is_connected(remote_of):
    """And a request that comes in through the address is heard by it."""
    way = _Way()
    remote = remote_of(way)
    heard = []

    def tell(connected):
        way.line.is_connected = connected
        way.line.changed.set()

    await remote.open("fake")
    await _until(remote, "open")
    way.line.heard = lambda: heard.append(1)
    code, (address, _) = remote.desk.code, await _pair(remote)
    assert heard
    remote.new_code()
    code = remote.desk.code
    tell(False)
    status = await _until(remote, "waiting")
    assert (status["reason"], status["code"]) == ("not_connected", None)
    # It is the same address that comes back, with all that belongs to it.
    assert remote.is_open and way.listener.running and not way.log
    with pytest.raises(WayError, match="not_open"):
        remote.new_code()
    tell(True)
    status = await _until(remote, "open")
    assert (status["reason"], status["address"]) == (None, address)
    assert remote.desk.code == code

    heard.clear()
    async with httpx.AsyncClient(trust_env=False) as other:
        await other.get(address, headers={"Host": "evil.example"})
    assert not heard


async def test_the_way_ends_with_the_entrance_and_with_the_tunnel(remote_of):
    way = _Way()
    remote = remote_of(way)
    await remote.open("fake")
    await _until(remote, "open")
    way.listener._server.should_exit = True
    assert (await _until(remote, "closed"))["reason"] == "entrance_stopped"

    await remote.open("fake")
    await _until(remote, "open")
    way.line.end("tunnel_ended")
    assert (await _until(remote, "closed"))["reason"] == "tunnel_ended"
    assert not way.listener.running


def _fixed():
    return _Way(temporary=False, reopens=True)


async def test_a_start_with_nothing_to_reopen_makes_no_way(app, monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(manager, "all_ways", lambda folder: pytest.fail("ways made"))
    remote = RemoteAccess(app, timing=QUICK)
    await remote.reopen()
    assert not remote.is_open
    await remote.shut_down()


async def test_a_restart_opens_every_way_that_was_opened_and_not_closed(
    remote_of, tmp_path
):
    remembered = tmp_path / "remote-access" / "reopen.json"

    def server():
        home, own, quick = _fixed(), _fixed(), _Way()
        home.id, own.id, quick.id = "home", "own", "quick"
        return remote_of(home, more=[own, quick])

    async def opened_by_a_start(count):
        remote = server()
        await remote.reopen()
        await _until_open(remote, count)
        return remote, {one["way"] for one in remote.status()["openings"]}

    remote = server()
    for way in ("home", "own", "quick"):
        await remote.open(way)
    await _until_open(remote, 3)
    await remote.shut_down()
    remote, ways = await opened_by_a_start(2)
    assert ways == {"home", "own"}
    # What a KT reads that opens one way only.
    assert json.loads(remembered.read_text())["way"] == "own"
    await remote.close(way_id="own")
    assert remote.is_open
    await remote.shut_down()
    remote, ways = await opened_by_a_start(1)
    assert ways == {"home"}
    await remote.close()
    await remote.shut_down()
    assert await opened_by_a_start(0)

    # Such a KT wrote the file, alone or after this one.
    for written in ({"way": "own"}, {"way": "own", "ways": ["home"]}):
        write_json(remembered, written)
        remote, ways = await opened_by_a_start(1)
        assert ways == {"own"}
        await remote.shut_down()


async def test_one_phone_uses_two_addresses_and_is_one_device(app, remote_of):
    """paired at one → a ticket lets it in at the other, where neither the cookie nor a
    used ticket of the first is worth anything → one closes, and only what came in there
    ends → the other one's end takes nobody else along → removed: it is out everywhere
    """

    @app.websocket("/ws/news")
    async def news(socket: WebSocket):
        await socket.accept()
        await socket.receive_text()

    home, away = _Way(temporary=False), _Way()
    away.id = "away"
    remote = remote_of(home, more=[away])
    for way in ("fake", "away"):
        await remote.open(way)
        await _until_open(remote, 1 if way == "fake" else 2)
    links = {one["way"]: one for one in remote.status()["code"]["links"]}
    at_home, outside = (links[way]["address"] for way in ("fake", "away"))
    # The code leads to the address opened last, and is good at each.
    assert remote.status()["address"] == outside
    _, cookie = await _pair(remote, at_home)
    (device,) = remote.status()["devices"]
    assert [a["address"] for a in remote.elsewhere(at_home)] == [outside]

    async def bring(address, ticket):
        async with httpx.AsyncClient(base_url=address, trust_env=False) as phone:
            answer = await phone.post("/pair/elsewhere", json={"ticket": ticket})
            given = "; ".join(f"{n}={v}" for n, v in answer.cookies.items())
            return [{"Cookie": given}] if given else []

    async def gets_in(address, headers):
        async with httpx.AsyncClient(base_url=address, trust_env=False) as phone:
            answer = await phone.get("/api/sessions/active", headers=headers)
        return answer.status_code == 200

    def listen(address, headers):
        url = address.replace("http", "ws") + "/ws/news"
        return connect(url, additional_headers=headers, origin=address)

    ticket = remote.ticket_for(device["id"], outside)
    assert not await gets_in(outside, cookie) and not await bring(at_home, ticket)
    (cookie_outside,) = await bring(outside, ticket)
    assert not await bring(outside, ticket)
    assert await gets_in(outside, cookie_outside) and await gets_in(at_home, cookie)
    assert not await gets_in(at_home, cookie_outside)
    (device,) = remote.status()["devices"]
    assert len(device["places"]) == 2

    async with (
        listen(at_home, cookie) as here,
        listen(outside, cookie_outside) as there,
    ):
        # A second phone waits at the address that stays.
        remote.new_code()
        code = remote.desk.code
        async with httpx.AsyncClient(base_url=at_home, trust_env=False) as other:
            started = (await other.post("/pair/start", json={"code": code})).json()
            await remote.close(way_id="away")
            async with asyncio.timeout(30):
                await there.wait_closed()
            assert there.close_code == 4410 and not away.listener.running
            assert home.listener.running and await gets_in(at_home, cookie)
            assert remote.desk.answer(remote.status()["request"]["id"], True)
            answer = await other.post("/pair/wait", json={"ticket": started["ticket"]})
            assert answer.json() == {"state": "allowed"}
        # The temporary address is gone, the phone is not.
        found = {one["id"]: one["places"] for one in remote.status()["devices"]}
        assert found[device["id"]] == [device["place"]] and len(found) == 2
        assert await remote.remove_device(device["id"])
        async with asyncio.timeout(30):
            await here.wait_closed()
        assert here.close_code == 4401


async def test_an_address_proves_itself_to_a_device_it_knows(remote_of):
    """By the login the device has there, or by its ticket."""
    first, second = _Way(), _Way()
    second.id = "second"
    remote = remote_of(first, more=[second])
    for count, way in enumerate(("fake", "second"), 1):
        await remote.open(way)
        await _until_open(remote, count)
    rows = {one["way"]: one["address"] for one in remote.status()["openings"]}
    here, there = rows["fake"], rows["second"]
    _, cookie = await _pair(remote, here)
    device, _, secret = cookie["Cookie"].partition("=")[2].partition(".")
    ticket = remote.ticket_for(device, there)
    number = "5" * 64

    def proof(shared, address, number=number):
        key = hashlib.sha256(shared.encode()).hexdigest().encode()
        text = f"kt-address\n{address}\n{number}".encode()
        return hmac.new(key, text, "sha256").hexdigest()

    async def asked(address, device=device, number=number):
        async with httpx.AsyncClient(base_url=address, trust_env=False) as app:
            body = {"device": device, "number": number}
            answer = await app.post("/pair/proof", json=body)
        assert secret not in answer.text and ticket not in answer.text
        return answer.json()["proofs"]

    assert await asked(here) == [proof(secret, here)]
    assert await asked(there) == [proof(ticket, there)]
    assert await asked(here, number="6" * 64) == [proof(secret, here, "6" * 64)]
    assert await asked(here, device="another") == await asked(here, number="1") == []


async def test_a_ticket_whose_body_comes_after_the_closing_is_worth_nothing(remote_of):
    """The address stays open for agents, so the slow request is still answered."""
    first, second = _Way(), _Way()
    second.id = "second"
    remote = remote_of(first, more=[second])
    await remote.open("fake")
    await _until_open(remote, 1)
    _, cookie = await _pair(remote)
    device = cookie["Cookie"].partition("=")[2].partition(".")[0]
    await remote.open("second", remote.agents)
    await remote.open("second")
    await _until_open(remote, 2)
    address = remote.status()["address"]
    body = json.dumps({"ticket": remote.ticket_for(device, address)}).encode()
    host = address.removeprefix("http://")
    reader, writer = await asyncio.open_connection(*host.split(":"))
    head = f"POST /pair/elsewhere HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n"
    kind = f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n"
    writer.write((head + kind).encode() + body[:5])
    await writer.drain()
    # An answer to a later request shows that this one is being read.
    async with httpx.AsyncClient(base_url=address, trust_env=False) as other:
        assert (await other.get("/")).status_code == 401
    await remote.close(way_id="second")
    writer.write(body[5:])
    await writer.drain()
    async with asyncio.timeout(30):
        said = await reader.read()
    writer.close()
    assert said.startswith(b"HTTP/1.1 401") and b"set-cookie" not in said.lower()
    (known,) = remote.status()["devices"]
    assert len(known["places"]) == 1


async def test_what_an_agent_sends_ends_with_the_address_it_came_to(app, remote_of):
    """Two calls of ``kt-link`` are on their way, one to each address; the one of the
    address that closes for the devices never gets to KT, though it stays for agents."""
    heard = []

    @app.post("/api/link/call")
    async def call(request: Request):
        heard.append(await request.json())
        return {"text": "done"}

    first, second = _Way(), _Way()
    second.id = "second"
    remote = remote_of(first, more=[second])
    await remote.open("fake")
    await remote.open("second", remote.agents)
    await remote.open("second")
    await _until_open(remote, 2)
    calls = []
    for row in remote.status()["openings"]:
        host = row["address"].removeprefix("http://")
        reader, writer = await asyncio.open_connection(*host.split(":"))
        body = json.dumps({"way": row["way"]}).encode()
        head = f"POST /api/link/call HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n"
        kind = f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n"
        writer.write((head + kind).encode() + body[:5])
        await writer.drain()
        # An answer to a later request shows that this one is being read.
        async with httpx.AsyncClient(base_url=row["address"], trust_env=False) as other:
            assert (await other.get("/")).status_code == 401
        calls.append((row["way"], reader, writer, body[5:]))
    await remote.close(way_id="second")
    for way, reader, writer, rest in calls:
        with suppress(OSError):
            writer.write(rest)
            await writer.drain()
            async with asyncio.timeout(30):
                said = await reader.read()
            assert (b"done" in said) == (way == "fake")
        writer.close()
    assert heard == [{"way": "fake"}]


async def test_the_address_for_an_agent_is_the_safest_then_the_one_that_stays(
    remote_of,
):
    """At another computer it needs an address that works for long, best with encryption."""
    ways = [
        _Way("http://192.168.1.5:8031", temporary=False),
        _Way("https://one.example.com"),
        _Way("https://two.example.com", temporary=False),
        _Way("https://three.example.com"),
    ]
    for way, name in zip(ways, ("fake", "one", "two", "three"), strict=True):
        way.id = name
    remote = remote_of(ways[0], more=ways[1:])
    assert remote.open_for_an_agent is None
    best = []
    for count, way in enumerate(ways, 1):
        await remote.open(way.id)
        await _until_open(remote, count)
        best.append(remote.open_for_an_agent)
    assert best == [ways[at]._target for at in (0, 1, 2, 2)]


async def test_who_waits_at_an_address_hears_the_answer_there_only(remote_of):
    first, second = _Way(), _Way()
    second.id = "second"
    remote = remote_of(first, more=[second])
    for count, way in enumerate(("fake", "second"), 1):
        await remote.open(way)
        await _until_open(remote, count)
    rows = {one["way"]: one["address"] for one in remote.status()["openings"]}
    async with httpx.AsyncClient(trust_env=False) as phone:
        body = {"code": remote.desk.code}
        started = (await phone.post(f"{rows['fake']}/pair/start", json=body)).json()
        assert remote.desk.answer(remote.status()["request"]["id"], True)
        ticket = {"ticket": started["ticket"]}
        answer = await phone.post(f"{rows['second']}/pair/wait", json=ticket)
        assert (answer.status_code, answer.json()) == (401, {"state": "gone"})
        # Its address closes: it waits no more, and the next code is good at the other.
        await remote.close(way_id="fake")
        assert remote.desk.request is None
    remote.new_code()
    assert remote.status()["code"]["link"].startswith(rows["second"])


async def test_the_home_network_opens_again_until_somebody_closes_it(
    remote_of, tmp_path
):
    (tmp_path / "home.json").write_text('{"port": 0}')
    network = ["127.0.0.1"]

    def server(timing=QUICK):
        home = HomeWay(tmp_path, lambda: network[0] if network else None)
        return remote_of(_Way(), timing, more=[home])

    async def comes_in():
        async with httpx.AsyncClient(base_url=address, trust_env=False) as phone:
            answer = await phone.get("/api/sessions/active", headers=cookie)
        return answer.status_code == 200

    remote = server()
    await remote.open("home")
    await _until(remote, "open")
    address, cookie = await _pair(remote)
    assert await comes_in()
    # A temporary address beside it changes nothing.
    await remote.open("fake")
    await _until_open(remote, 2)
    await remote.close(way_id="fake")
    assert await comes_in()
    await remote.shut_down()

    remote = server()
    await remote.reopen()
    await _until(remote, "open")
    assert await comes_in()
    # Another server leaves the known port to this one, unless somebody opens it there.
    beside = server()
    await beside.reopen()
    assert (await _until(beside, "waiting"))["reason"] == "open_elsewhere"
    await beside.shut_down()
    await remote.shut_down()

    # A laptop starts before it is in a network.
    network.clear()
    remote = server()
    await remote.reopen()
    assert (await _until(remote, "waiting"))["reason"] == "no_network"
    network.append("127.0.0.1")
    await _until(remote, "open")
    assert await comes_in()

    beside = server()
    await beside.open("home")
    assert (await _until(beside, "open"))["address"] != address
    await beside.shut_down()
    await remote.shut_down()
    remote = server()
    await remote.reopen()
    assert (await _until(remote, "open"))["address"] == address

    # Another program has the port at two starts; then the address is the one of before.
    await remote.shut_down()
    own, spares = int(address.rpartition(":")[2]), []
    with socket.create_server(("127.0.0.1", own)):
        for _ in range(2):
            remote = server(Timing(again=0.02, port=0))
            await remote.reopen()
            spares.append((await _until(remote, "open"))["address"])
            await remote.shut_down()
    assert spares[0] == spares[1] != address
    # Who holds it may be about to end: the port is waited for.
    leaving = socket.create_server(("127.0.0.1", own))
    remote = server(Timing(again=0.02, port=600))
    await remote.reopen()
    asyncio.get_running_loop().call_later(0.05, leaving.close)
    assert (await _until(remote, "open", seconds=60))["address"] == address
    assert await comes_in()

    # Closed is closed: for a server that waits for the address, and for every start.
    beside = server(Timing(again=0.5))
    await beside.reopen()
    await _until(beside, "waiting")
    await remote.close()
    assert (await _until(beside, "closed", "open"))["state"] == "closed"
    assert beside.status()["reason"] is None
    await remote.open("home")
    await _until(remote, "open")
    await remote.open("fake")
    await _until(remote, "open")
    await remote.close()
    for closed in (remote, beside):
        await closed.shut_down()
    remote = server()
    await remote.reopen()
    assert not remote.is_open


async def test_a_fixed_address_that_was_lost_is_opened_again(remote_of):
    way = _fixed()
    remote = remote_of(way, timing=dataclasses.replace(QUICK, again=0.2))
    await remote.open("fake")
    await _until(remote, "open")
    way.line.end("tunnel_ended")
    status = await _until(remote, "waiting")
    assert status["reason"] == "tunnel_ended" and remote.is_open
    assert not way.listener.running
    status = await _until(remote, "open")
    assert status["reason"] is None
    # Closing while it waits ends the waiting.
    way.line.end("tunnel_ended")
    await _until(remote, "waiting")
    await remote.close()
    assert remote.status()["state"] == "closed" and remote.status()["reason"] is None


async def test_an_address_that_never_worked_is_not_tried_again(remote_of):
    way = _fixed()

    async def connect(_listener):
        raise WayError("tunnel_failed")

    way.connect = connect
    never = remote_of(way)
    await never.open("fake")
    assert (await _until(never, "closed"))["reason"] == "tunnel_failed"
    after = remote_of(_fixed())
    await after.reopen()
    assert not after.is_open


async def test_a_second_server_waits_for_the_address_of_the_first(remote_of):
    first, second = remote_of(_fixed()), remote_of(_fixed())
    await first.open("fake")
    await _until(first, "open")
    await second.reopen()
    status = await _until(second, "waiting")
    # Waiting for another server is no reason for this one to stay.
    assert status["reason"] == "open_elsewhere" and not second.is_open
    await first.shut_down()
    await _until(second, "open")


async def test_what_is_closed_at_one_server_stays_closed_at_the_one_that_waits(
    remote_of,
):
    """Devices and machines at one address → closed for the devices only → that server
    ends → the other one opens it for the machines, now and at every start."""

    def sides(remote):
        return remote.status()["state"], remote.status()["machines"]["state"]

    async def until(remote, *states):
        async with asyncio.timeout(30):
            while sides(remote) != states:
                await asyncio.sleep(0.01)

    first = remote_of(_fixed())
    second = remote_of(_fixed(), timing=dataclasses.replace(QUICK, again=0.2))
    await first.open("fake")
    await first.open("fake", first.machines)
    await until(first, "open", "open")
    await second.reopen()
    await until(second, "waiting", "waiting")
    await first.close()
    await until(second, "closed", "waiting")
    await first.shut_down()
    await until(second, "closed", "open")
    async with httpx.AsyncClient(trust_env=False) as phone:
        address = second.status()["machines"]["address"]
        started = await phone.post(f"{address}/pair/start", json={"code": "x"})
        assert started.json()["detail"]["error"] == "pairing_required"
    await second.shut_down()
    third = remote_of(_fixed())
    await third.reopen()
    await until(third, "closed", "open")


async def test_who_saw_the_other_program_hears_of_its_end(remote_of, monkeypatch):
    """It starts, is shown and ends, all between two looks of the switch."""
    runs, looked = [], asyncio.Event()

    def runs_at(home, place):
        looked.set()
        return bool(runs)

    monkeypatch.setattr(manager, "runs_at", runs_at)
    way = _fixed()
    way.setup = SimpleNamespace(
        address=lambda: "https://a.test", status=dict, stop=AsyncMock()
    )
    remote = remote_of(way, dataclasses.replace(QUICK, look=0.3))

    def other():
        return remote.status()["ways"][0]["stop_other"]

    await remote.open("fake")
    await asyncio.wait_for(looked.wait(), 30)
    await _until(remote, "open")
    assert other() is None
    runs.append("kt mcp-serve")
    assert other() is not None
    runs.clear()
    seen = remote.version
    async with asyncio.timeout(30):
        while remote.version == seen:
            await asyncio.sleep(0.01)
    assert other() is None


async def test_a_reopened_way_says_what_is_missing(remote_of):
    before = remote_of(_fixed())
    await before.open("fake")
    await _until(before, "open")
    await before.shut_down()
    way = _fixed()
    way.missing = lambda: "program_missing"
    after = remote_of(way)
    await after.reopen()
    status = after.status()
    assert (status["state"], status["reason"]) == ("closed", "program_missing")


async def test_devices_end_with_a_temporary_address_only(remote_of):
    for temporary, left in ((True, 0), (False, 1)):
        remote = remote_of(_Way(temporary=temporary))
        await remote.open("fake")
        await _until(remote, "open")
        await _pair(remote)
        assert len(remote.status()["devices"]) == 1
        await remote.close()
        assert len(remote.status()["devices"]) == left


async def test_a_way_that_cannot_open_says_why(remote_of, tmp_path):
    away = HomeWay(tmp_path, lambda: None)
    remote = remote_of(away)
    assert remote.status()["ways"][0]["missing"] == "no_network"
    for way, reason in (("home", "nothing_to_download"), ("nothing", "unknown_way")):
        with pytest.raises(WayError) as refused:
            remote.download(way)
        assert refused.value.reason == reason
    for way, reason in (("home", "no_network"), ("nothing", "unknown_way")):
        with pytest.raises(WayError) as refused:
            await remote.open(way)
        assert refused.value.reason == reason
    assert not remote.is_open


async def test_closing_before_the_first_step_leaves_it_closed(remote_of):
    remote = remote_of(_Way())
    await remote.open("fake")
    await remote.close()
    assert remote.status()["state"] == "closed" and not remote.is_open


async def test_opening_again_closes_the_first(remote_of):
    way = _Way()
    remote = remote_of(way)
    await remote.open("fake")
    await _until(remote, "open")
    first = way.listener
    await remote.open("fake")
    assert not first.running
    await _until(remote, "open")
    assert way.listener is not first


async def test_a_device_can_close_the_way_it_came_in_through(app, remote_of):
    """That cuts off the very request that asked for it, and still finishes."""
    first, second = _Way(temporary=False), _Way(temporary=False)
    second.id = "second"
    remote = remote_of(first, more=[second])

    @app.post("/close")
    async def close():
        await remote.close(way_id="fake")

    for count, way in enumerate(("second", "fake"), 1):
        await remote.open(way)
        await _until_open(remote, count)
    address, cookie = await _pair(remote)
    async with httpx.AsyncClient(base_url=address, trust_env=False) as phone:
        with pytest.raises(httpx.HTTPError):
            (await phone.post("/close", headers=cookie)).raise_for_status()
    async with asyncio.timeout(30):
        while remote.status()["way"] != "second":
            await asyncio.sleep(0.01)
    assert second.listener.running and not first.listener.running


@pytest.mark.parametrize(
    "reopens, end, code",
    [
        (False, "close", 4410),
        (True, "close", 4410),
        (True, "one of two", 4410),
        # A fixed address comes back: with the server, or with the lost connection.
        (False, "shut_down", 4410),
        (True, "shut_down", 1001),
        (True, "lost", 1001),
    ],
)
async def test_an_open_page_hears_whether_the_address_comes_back(
    app, remote_of, reopens, end, code
):
    @app.websocket("/ws/news")
    async def news(socket: WebSocket):
        await socket.accept()
        await socket.receive_text()

    way, other = _Way(temporary=not reopens, reopens=reopens), _Way()
    other.id = "other"
    remote = remote_of(way, more=[other])
    await remote.open("fake")
    await _until(remote, "open")
    address, cookie = await _pair(remote)
    url = address.replace("http", "ws") + "/ws/news"
    async with connect(url, additional_headers=cookie, origin=address) as page:
        match end:
            case "one of two":
                await remote.open("other")
                await _until_open(remote, 2)
                await remote.close(way_id="fake")
            case "lost":
                way.line.end("tunnel_ended")
            case _:
                await getattr(remote, end)()
        async with asyncio.timeout(30):
            await page.wait_closed()
            while not way.log:
                await asyncio.sleep(0.01)
    assert page.close_code == code
    # It was said while the tunnel still led to the page.
    assert way.log[0] == ("line closed", True)


async def test_nobody_gets_in_while_the_address_closes(remote_of):
    way = _Way()
    remote = remote_of(way)
    await remote.open("fake")
    await _until(remote, "open")
    address, cookie = await _pair(remote)
    _gate_of(remote).closing = True
    async with httpx.AsyncClient(base_url=address, trust_env=False) as phone:
        for headers in (cookie, {}):
            answer = await phone.get("/api/sessions/active", headers=headers)
            assert answer.status_code == 503 and not answer.content


@pytest.mark.parametrize("trouble", ["hangs", "fails"])
async def test_the_tunnel_ends_when_the_pages_cannot_be_told(
    remote_of, monkeypatch, trouble
):
    way = _Way()
    remote = remote_of(way)
    await remote.open("fake")
    await _until(remote, "open")
    end_all = remote.connections.end_all

    async def first_time(code):
        monkeypatch.setattr(remote.connections, "end_all", end_all)
        if trouble == "fails":
            raise OSError("broken")
        await asyncio.Event().wait()

    monkeypatch.setattr(remote.connections, "end_all", first_time)
    async with asyncio.timeout(30):
        await remote.close()
    assert way.log == [("line closed", True)] and not way.listener.running
    status = remote.status()
    assert (status["state"], status["address"]) == ("closed", None)
