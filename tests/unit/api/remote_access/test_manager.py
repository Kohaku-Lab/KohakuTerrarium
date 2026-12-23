"""The switch with a real entrance on loopback and ways that do what a test needs."""

import asyncio
import dataclasses

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.remote_access.manager import RemoteAccess, Timing
from kohakuterrarium.api.remote_access.ways.base import Line, WayError
from kohakuterrarium.api.remote_access.ways.home import HomeWay

QUICK = Timing(recheck=60, first_answer=0.3, retry=0.02, longest_retry=0.05, unused=60)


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
    experimental = True
    download = setup = None

    def __init__(self, target=None, temporary=True):
        self.temporary = temporary
        self.log = []
        self.line = self.listener = None
        self._target = target

    def missing(self):
        return None

    def listen_at(self):
        return "127.0.0.1", 0

    async def connect(self, listener):
        self.listener = listener
        self.line = _Line(self, self._target or f"http://127.0.0.1:{listener.port}")
        return self.line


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

    def make(way, timing=QUICK, **options):
        remote = RemoteAccess(app, ways=[way], timing=timing, **options)
        made.append(remote)
        return remote

    yield make
    for remote in made:
        await remote.close()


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


async def test_open_pair_use_remove_and_close(remote_of):
    way = _Way()
    remote = remote_of(way)
    assert remote.status()["state"] == "closed" and not remote.is_open
    with pytest.raises(WayError, match="not_open"):
        remote.new_code()
    await remote.open("fake")
    assert remote.is_open and remote.status()["code"] is None
    status = await _until(remote, "open")
    assert status["code"]["seconds_left"] > 290
    assert status["code"]["qr"]["path"].startswith("M2 2h1v1h-1z")

    address, cookies = await _pair(remote)
    async with httpx.AsyncClient(base_url=address, trust_env=False) as phone:
        path = "/api/sessions/active"
        assert (await phone.get(path)).status_code == 401
        assert (await phone.get(path, headers=cookies)).json() == ["secret"]
        device = remote.status()["devices"][0]
        assert await remote.remove_device(device["id"])
        assert (await phone.get(path, headers=cookies)).status_code == 401

    await remote.close()
    status = remote.status()
    assert (status["state"], status["address"], status["reason"]) == (
        "closed",
        None,
        None,
    )
    # The tunnel ended while its entrance still stood.
    assert way.log == [("line closed", True)]
    async with httpx.AsyncClient(trust_env=False) as phone:
        with pytest.raises(httpx.ConnectError):
            await phone.get(address)


async def test_the_way_closes_when_kt_gets_in_unpaired(remote_of, app):
    async def open_door(origin, proof):
        return "open"

    way = _Way()
    remote = remote_of(way, check=open_door)
    versions = remote.version
    await remote.open("fake")
    status = await _until(remote, "closed")
    assert status["reason"] == "not_protected" and remote.version > versions
    assert way.log == [("line closed", True)] and not way.listener.running


async def test_a_later_open_door_closes_too_and_a_new_connection_is_checked(remote_of):
    answers = ["blocked", "blocked", "open"]
    checks = []

    async def check(origin, proof):
        checks.append(origin)
        return answers[len(checks) - 1]

    way = _Way()
    remote = remote_of(way, check=check)
    await remote.open("fake")
    await _until(remote, "open")
    code = remote.desk.code
    way.line.changed.set()
    await asyncio.sleep(0.05)
    assert len(checks) == 2 and remote.status()["state"] == "open"
    assert remote.desk.code == code
    way.line.changed.set()
    assert (await _until(remote, "closed"))["reason"] == "not_protected"


async def test_no_code_is_shown_until_the_address_answers(remote_of):
    reachable = asyncio.Event()

    async def check(origin, proof):
        return "blocked" if reachable.is_set() else "unreachable"

    remote = remote_of(
        _Way(), check=check, timing=dataclasses.replace(QUICK, first_answer=60)
    )
    await remote.open("fake")
    status = await _until(remote, "checking")
    assert status["code"] is None and status["address"]
    with pytest.raises(WayError, match="not_open"):
        remote.new_code()
    reachable.set()
    assert (await _until(remote, "open"))["code"] is not None


async def test_an_address_that_never_answers_is_given_up(remote_of):
    remote = remote_of(_Way(target="http://127.0.0.1:9"))
    await remote.open("fake")
    assert (await _until(remote, "closed", seconds=20))["reason"] == "unreachable"


async def test_an_address_that_leads_past_the_entrance_is_closed(remote_of, app):
    """The one mistake that matters most: the tunnel ends at KT itself."""
    past = remote_of(_Way())
    await past.open("fake")
    await _until(past, "open")
    # An entrance whose gate lets everybody in stands for KT's own port.
    past_gate = past._ways["fake"].listener.gate
    device, _ = past.devices.add("anybody", "x")
    past_gate._device_of = lambda headers: device
    remote = remote_of(_Way(target=past.status()["address"]))
    await remote.open("fake")
    assert (await _until(remote, "closed"))["reason"] == "not_protected"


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


async def test_only_a_temporary_way_closes_when_nobody_uses_it(remote_of):
    timing = dataclasses.replace(QUICK, unused=0.2)
    remote = remote_of(_Way(), timing=timing)
    await remote.open("fake")
    await _until(remote, "open")
    assert (await _until(remote, "closed"))["reason"] == "unused"

    steady = remote_of(_Way(temporary=False), timing=timing)
    await steady.open("fake")
    await _until(steady, "open")
    await asyncio.sleep(0.4)
    assert steady.status()["state"] == "open"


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
    assert remote.status()["ways"] == [
        {
            "id": "home",
            "experimental": False,
            "missing": "no_network",
            "download": None,
            "fixed": False,
            "setup": None,
            "address": None,
        }
    ]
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
