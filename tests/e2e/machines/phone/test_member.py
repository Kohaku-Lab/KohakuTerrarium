"""The phone as a machine of a computer: the program that the app starts beside its KT."""

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.e2e.machines._lab_harness import (
    LAB_TOKEN,
    OP_TIMEOUT,
    RealLabHost,
    install_scripted_llm,
)
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(180)
START = OP_TIMEOUT * 5


class _App:
    """What the service of the app does: starts the member, reads its state, ends it."""

    def __init__(self, folder: Path) -> None:
        self.phone, self.own = folder / "kt", folder / "kt-member"
        for path in (self.phone, self.own):
            path.mkdir(parents=True)

    def start(self, host: str, *, since: float = 1.0) -> subprocess.Popen:
        """``since``: when the user switched it on."""
        (self.own / "shutdown").unlink(missing_ok=True)
        environment = {
            **os.environ,
            "KT_PROFILE": "mobile",
            "KT_CONFIG_DIR": str(self.own),
            "KT_PHONE_CONFIG_DIR": str(self.phone),
            "KT_HOST_URL": host,
            "KT_HOST_TOKEN": LAB_TOKEN,
            "KT_CLIENT_NAME": "Pixel",
            "KT_MEMBER_SINCE": str(since),
        }
        environment.pop("KT_SESSION_DIR", None)
        command = [sys.executable, "-m", "kohakuterrarium.cli.worker.phone"]
        return subprocess.Popen(command, env=environment)

    def state(self) -> str:
        try:
            return json.loads((self.own / "member.json").read_text("utf-8"))["state"]
        except FileNotFoundError:
            return ""

    async def end(self, member: subprocess.Popen) -> int:
        (self.own / "shutdown").touch()
        return await asyncio.to_thread(member.wait, 30)


async def test_a_phone_is_a_machine_until_the_app_ends_it(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "host-sessions"))
    install_scripted_llm(monkeypatch)
    app = _App(tmp_path / "phone")
    (app.phone / "work").mkdir()
    (app.phone / "work" / "list.md").write_text("milk", encoding="utf-8")
    async with RealLabHost(tmp_path) as host:
        joined = host.host_engine.alive_clients
        for _round in range(2):
            member = app.start(host.lab_ws_url)
            try:
                await wait_until(lambda: "Pixel" in set(joined()), timeout=START)
                await wait_until(lambda: app.state() == "connected")
                # Its creatures work on the files of the KT of the phone.
                if os.name != "nt":
                    assert (app.own / "work" / "list.md").read_text("utf-8") == "milk"
                assert await app.end(member) == 0
                await wait_until(lambda: "Pixel" not in set(joined()), timeout=START)
            finally:
                member.kill()


async def test_one_that_was_disconnected_there_comes_back_when_it_is_switched_on(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "host-sessions"))
    install_scripted_llm(monkeypatch)
    app = _App(tmp_path / "phone")
    async with RealLabHost(tmp_path) as host:
        for since, state in ((1.0, "parted"), (time.time() + 3600, "connected")):
            member = app.start(host.lab_ws_url, since=since)
            try:
                if state == "parted":
                    await wait_until(lambda: app.state() == "connected", timeout=START)
                    path = "/api/lab/clients/Pixel/disconnect"
                    assert (await host.http.post(path)).status_code == 200
                    await wait_until(lambda: app.state() == "parted", timeout=START)
                    assert await app.end(member) == 0
                    # The phone was restarted, and nobody has switched it on again.
                    member = app.start(host.lab_ws_url, since=since)
                    await wait_until(lambda: app.state() == "not_yet", timeout=START)
                await wait_until(lambda s=state: app.state() == s, timeout=START)
                assert await app.end(member) == 0
            finally:
                member.kill()


async def test_the_app_is_told_why_the_computer_is_not_reached(tmp_path):
    app = _App(tmp_path / "phone")
    member = app.start("ws://127.0.0.1:9")
    try:
        await wait_until(lambda: app.state() == "not_yet", timeout=START)
        file = app.own / "member.json"
        why = lambda: json.loads(file.read_text("utf-8"))["why"]  # noqa: E731
        await wait_until(lambda: "127.0.0.1:9" in why(), timeout=START)
        assert await app.end(member) == 0
    finally:
        member.kill()
