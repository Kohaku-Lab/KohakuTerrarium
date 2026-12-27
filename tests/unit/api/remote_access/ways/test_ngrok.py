"""The address of an ngrok account, over a fake ngrok."""

import asyncio
import json
import logging

import pytest

from kohakuterrarium.api.remote_access.manager import RemoteAccess, Timing
from kohakuterrarium.api.remote_access.ways.ngrok import NgrokWay

from tests.helpers.network.fake_internet import FakeInternet, name_known
from tests.helpers.network.fake_tunnel_programs import NGROK_NAME, about, launcher

KEY = "2abcDEF_" * 5
WRONG = "wrong" + KEY


async def _kt(scope, receive, send):
    raise AssertionError("nobody is paired")


@pytest.fixture
async def remote(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    installed = {"ngrok": str(launcher(tmp_path, "ngrok"))}
    way = NgrokWay(tmp_path, name_known, installed.get)
    timing = Timing(first_answer=2, retry=0.05, longest_retry=0.1)
    reached = FakeInternet(tmp_path).leads_here
    remote = RemoteAccess(_kt, ways=[way], timing=timing, leads_here=reached)
    remote.installed = installed
    yield remote
    await remote.shut_down()


async def _open(remote, state):
    await remote.open("ngrok")
    async with asyncio.timeout(20):
        while remote.status()["state"] != state:
            await asyncio.sleep(0.02)
    return remote.status()


async def test_the_accounts_own_address_is_used_and_remembered(remote, tmp_path):
    entry = remote.status()["ways"][0]
    assert entry["setup"]["step"] == "key" and entry["fixed"]
    # As it is copied from the website, with the command around it.
    remote.set_up("ngrok", {"key": f"ngrok config add-authtoken {KEY}", "name": ""})
    assert remote.status()["ways"][0]["setup"] is None
    assert KEY not in json.dumps(remote.status())
    status = await _open(remote, "open")
    assert status["address"] == f"https://{NGROK_NAME}"
    assert status["ways"][0]["address"] == f"https://{NGROK_NAME}"
    args = about(tmp_path)["args"]
    assert "--url" not in args and "--inspect=false" in args
    assert KEY not in " ".join(args)


async def test_an_address_of_a_paid_plan_is_asked_for(remote, tmp_path):
    remote.set_up("ngrok", {"key": KEY, "name": "kt.example.com"})
    status = await _open(remote, "open")
    assert status["address"] == "https://kt.example.com"
    assert "https://kt.example.com" in about(tmp_path)["args"]


async def test_a_refused_key_is_named_by_its_code_and_never_logged(remote, caplog):
    caplog.set_level(logging.DEBUG)
    remote.set_up("ngrok", {"key": WRONG})
    status = await _open(remote, "closed")
    assert (status["reason"], status["reason_detail"]) == (
        "key_refused",
        "ERR_NGROK_105",
    )
    assert WRONG not in caplog.text and WRONG not in json.dumps(status)
    await remote.forget_setup("ngrok")
    entry = remote.status()["ways"][0]
    assert entry["setup"]["step"] == "key" and entry["address"] is None
    assert remote.status()["reason"] is None


async def test_other_refusals_and_a_missing_program(remote, tmp_path):
    remote.set_up("ngrok", {"key": KEY})
    (tmp_path / "refuse").touch()
    status = await _open(remote, "closed")
    assert (status["reason"], status["reason_detail"]) == (
        "ngrok_refused",
        "ERR_NGROK_334",
    )
    remote.installed.clear()
    assert remote.status()["ways"][0]["missing"] == "ngrok_missing"
