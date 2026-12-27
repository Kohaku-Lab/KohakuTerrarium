"""The switch with a real entrance on loopback and ways that do what a test needs."""

import asyncio
import dataclasses
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI, WebSocket
from websockets.asyncio.client import connect

from kohakuterrarium.api.remote_access import manager
from kohakuterrarium.api.remote_access.manager import RemoteAccess, Timing
from kohakuterrarium.api.remote_access.ways.base import Line, WayError
from kohakuterrarium.api.remote_access.ways.home import HomeWay

QUICK = Timing(first_answer=0.3, retry=0.02, longest_retry=0.05, again=0.02)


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
    serves = ("devices", "agents")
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
    return remote._phones.opening.gate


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


async def _pair(remote) -> tuple[str, dict[str, str]]:
    """Pair over the network, the way the page does it."""
    status = remote.status()
    code = status["code"]["link"].partition("#pair=")[2]
    async with httpx.AsyncClient(base_url=status["address"], trust_env=False) as phone:
        started = (await phone.post("/pair/start", json={"code": code})).json()
        asked = remote.status()["request"]
        assert asked["number"] == started["number"]
        assert remote.desk.answer(asked["id"], True)
        ticket = {"ticket": started["ticket"]}
        answer = await phone.post("/pair/wait", json=ticket)
        assert answer.json() == {"state": "allowed"}
        name, value = next(iter(phone.cookies.items()))
        return status["address"], {"Cookie": f"{name}={value}"}


@pytest.mark.parametrize("news", ["a new connection", "a code"])
async def test_a_lost_address_waits_without_a_code_and_comes_back(remote_of, news):
    here, asked = True, []

    async def leads_here(origin, proof):
        asked.append(origin)
        return here

    way = _Way()
    remote = remote_of(way, leads_here=leads_here)

    def tell():
        remote.new_code() if news == "a code" else way.line.changed.set()

    await remote.open("fake")
    await _until(remote, "open")
    tell()
    async with asyncio.timeout(5):
        while len(asked) < 2:
            await asyncio.sleep(0.01)
    assert remote.status()["code"] is not None

    here = False
    tell()
    code = remote.desk.code
    status = await _until(remote, "waiting")
    assert (status["reason"], status["code"]) == ("unreachable", None)
    # It is the same address that comes back, with all that belongs to it.
    assert remote.is_open and way.listener.running and not way.log
    with pytest.raises(WayError, match="not_open"):
        remote.new_code()
    here = True
    status = await _until(remote, "open")
    assert status["reason"] is None and remote.desk.code == code


async def test_no_code_is_shown_until_the_address_answers(remote_of):
    reachable, asked = asyncio.Event(), asyncio.Event()

    async def leads_here(origin, proof):
        asked.set()
        return reachable.is_set()

    remote = remote_of(
        _Way(),
        leads_here=leads_here,
        timing=dataclasses.replace(QUICK, first_answer=60),
    )
    await remote.open("fake")
    await asyncio.wait_for(asked.wait(), 5)
    status = remote.status()
    assert (status["state"], status["code"]) == ("opening", None) and status["address"]
    with pytest.raises(WayError, match="not_open"):
        remote.new_code()
    reachable.set()
    assert (await _until(remote, "open"))["code"] is not None


async def _no_answer(origin, proof):
    return False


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


@pytest.mark.parametrize("way", [_Way(), _Way(temporary=False)])
async def test_the_other_ways_stay_closed_after_a_restart(remote_of, way):
    # Opening one of them also ends what a fixed address had left behind.
    fixed = remote_of(_fixed())
    await fixed.open("fake")
    await _until(fixed, "open")
    await fixed.shut_down()
    way.id = "other"
    remote = remote_of(way)
    await remote.open("other")
    await _until(remote, "open")
    await remote.shut_down()
    for again in (remote_of(way), remote_of(_fixed())):
        await again.reopen()
        assert not again.is_open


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
    never = remote_of(_fixed(), leads_here=_no_answer)
    await never.open("fake")
    assert (await _until(never, "closed", seconds=20))["reason"] == "unreachable"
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
    await asyncio.wait_for(looked.wait(), 5)
    await _until(remote, "open")
    assert other() is None
    runs.append("kt mcp-serve")
    assert other() is not None
    runs.clear()
    seen = remote.version
    async with asyncio.timeout(5):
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


async def test_a_device_can_switch_the_way_it_came_in_through(app, remote_of):
    """The switch cuts off the very request that asked for it, and still finishes."""
    first, second = _Way(temporary=False), _Way(temporary=False)
    second.id = "second"
    remote = remote_of(first, more=[second])

    @app.post("/switch")
    async def switch():
        await remote.open("second")

    await remote.open("fake")
    await _until(remote, "open")
    address, cookie = await _pair(remote)
    async with httpx.AsyncClient(base_url=address, trust_env=False) as phone:
        with pytest.raises(httpx.HTTPError):
            (await phone.post("/switch", headers=cookie)).raise_for_status()
    async with asyncio.timeout(5):
        while remote.status()["way"] != "second":
            await asyncio.sleep(0.01)
    await _until(remote, "open")
    assert second.listener.running and not first.listener.running


@pytest.mark.parametrize(
    "reopens, end, code",
    [
        (False, "close", 4410),
        (True, "close", 4410),
        (True, "switch", 4410),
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
            case "switch":
                await remote.open("other")
            case "lost":
                way.line.end("tunnel_ended")
            case _:
                await getattr(remote, end)()
        async with asyncio.timeout(5):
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
    async with asyncio.timeout(5):
        await remote.close()
    assert way.log == [("line closed", True)] and not way.listener.running
    status = remote.status()
    assert (status["state"], status["address"]) == ("closed", None)
