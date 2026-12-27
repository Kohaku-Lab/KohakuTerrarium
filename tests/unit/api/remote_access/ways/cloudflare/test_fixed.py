"""A name of the user's own domain, from the login to a restart, over a fake account."""

import asyncio

import httpx
import pytest

from kohakuterrarium.api.remote_access.manager import RemoteAccess, Timing
from kohakuterrarium.api.remote_access.ways.base import WayError
from kohakuterrarium.api.remote_access.ways.cloudflare.fixed import CloudflareFixedWay
from kohakuterrarium.api.remote_access.ways.download import ProgramDownload

from tests.helpers.network.fake_internet import FakeInternet, name_known
from tests.helpers.network.fake_tunnel_programs import (
    LOGIN_PAGE,
    TUNNEL_ID,
    about,
    launcher,
)

WAY = "cloudflare_fixed"
TIMING = Timing(first_answer=2, retry=0.05, longest_retry=0.1)


async def _kt(scope, receive, send):
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"kt"})


@pytest.fixture
async def make(tmp_path, monkeypatch):
    """Servers one after another, over the same config folder and account."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    made = []

    class Program:
        present = available = True

        def path(self):
            return launcher(tmp_path, "cloudflared")

    def make():
        way = CloudflareFixedWay(
            tmp_path, ProgramDownload(Program()), name_known, tmp_path / "home"
        )
        reached = FakeInternet(tmp_path).leads_here
        made.append(RemoteAccess(_kt, ways=[way], timing=TIMING, leads_here=reached))
        return made[-1]

    yield make
    for remote in made:
        await remote.shut_down()


async def _until(happens):
    async with asyncio.timeout(20):
        while not (found := happens()):
            await asyncio.sleep(0.02)
    return found


def _setup(remote):
    return remote.status()["ways"][0]["setup"]


async def _log_in(remote, folder):
    remote.log_in(WAY)
    remote.log_in(WAY)
    assert await _until(lambda: _setup(remote)["link"]) == LOGIN_PAGE
    (folder / "logged_in").touch()
    await _until(lambda: _setup(remote)["step"] == "name")
    assert _setup(remote)["link"] is None and _setup(remote)["reason"] is None


async def _choose(remote, name):
    remote.set_up(WAY, {"name": name})
    await _until(lambda: not (_setup(remote) or {}).get("busy"))
    return _setup(remote)


async def test_set_up_once_open_restart_and_start_over(make, tmp_path):
    remote = make()
    assert remote.status()["ways"][0]["missing"] == "setup_needed"
    with pytest.raises(WayError, match="setup_needed"):
        await remote.open(WAY)
    with pytest.raises(WayError, match="wrong_step"):
        remote.set_up(WAY, {"name": "kt.example.com"})
    await _log_in(remote, tmp_path)
    assert (await _choose(remote, "https://KT.example.com/")) is None
    entry = remote.status()["ways"][0]
    assert entry["address"] == "https://kt.example.com" and entry["missing"] is None

    await remote.open(WAY)
    await _until(lambda: remote.status()["state"] == "open")
    assert remote.status()["address"] == "https://kt.example.com"
    args = about(tmp_path)["args"]
    assert args[-2:] == ["run", TUNNEL_ID] and "--no-autoupdate" in args
    code = remote.status()["code"]["link"].partition("#pair=")[2]
    internet = FakeInternet(tmp_path)
    async with httpx.AsyncClient(
        base_url="https://kt.example.com", transport=internet
    ) as phone:
        started = (await phone.post("/pair/start", json={"code": code})).json()
        remote.desk.answer(remote.desk.request.id, True)
        await phone.post("/pair/wait", json={"ticket": started["ticket"]})
        await remote.shut_down()
        (tmp_path / "about.json").unlink()

        # A restart opens nothing by itself, and keeps address and device.
        later = make()
        assert not later.is_open and len(later.status()["devices"]) == 1
        await later.open(WAY)
        await _until(lambda: later.status()["state"] == "open")
        assert (await phone.get("/")).text == "kt"

        await later.forget_setup(WAY)
        assert not later.is_open and later.status()["devices"] == []
        assert _setup(later)["step"] == "name"
    # The name still leads to KT's tunnel, so it can be chosen again.
    assert (await _choose(make(), "kt.example.com")) is None
    assert len((tmp_path / "made").read_text().split()) == 1


async def test_names_that_do_not_work_say_why_and_can_be_chosen_again(make, tmp_path):
    remote = make()
    await _log_in(remote, tmp_path)
    for name in (
        "",
        "kt",
        "a b.example.com",
        "--help",
        "x.example.com --overwrite-dns",
    ):
        with pytest.raises(WayError, match="name_invalid"):
            remote.set_up(WAY, {"name": name})
    assert (await _choose(remote, "taken.example.com"))["reason"] == "name_taken"
    other = await _choose(remote, "kt.other.org")
    assert (other["reason"], other["detail"]) == ("wrong_domain", "example.com")
    # One tunnel serves every try, until the account does not know it any more.
    assert len((tmp_path / "made").read_text().split()) == 1
    assert (await _choose(remote, "gone.example.com")) is None
    assert len((tmp_path / "made").read_text().split()) == 2
    assert len(list((tmp_path / "cloudflare").glob("kohakuterrarium-*"))) == 1


async def test_a_try_without_network_loses_neither_tunnel_nor_name(make, tmp_path):
    """Fault: the known tunnel was forgotten, and its name was refused as taken."""
    remote = make()
    await _log_in(remote, tmp_path)
    assert (await _choose(remote, "kt.example.com")) is None
    await remote.forget_setup(WAY)
    (tmp_path / "refuse").touch()
    assert (await _choose(remote, "kt.example.com"))["reason"] == "setup_failed"
    (tmp_path / "refuse").unlink()
    assert (await _choose(make(), "kt.example.com")) is None


async def test_a_login_that_is_given_up_can_be_started_again(make, tmp_path):
    remote = make()
    (tmp_path / "refuse").touch()
    remote.log_in(WAY)
    await _until(lambda: _setup(remote)["reason"])
    assert _setup(remote)["reason"] == "login_failed" and not _setup(remote)["busy"]
    (tmp_path / "refuse").unlink()
    await _log_in(remote, tmp_path)
    (tmp_path / "refuse").touch()
    assert (await _choose(remote, "kt.example.com"))["reason"] == "setup_failed"
