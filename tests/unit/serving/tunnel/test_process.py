"""A tunnel program lives exactly as long as KT wants it to, whoever ends first."""

import asyncio
import json
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import psutil
import pytest

from kohakuterrarium.serving.tunnel.owner import passed_environment
from kohakuterrarium.serving.tunnel.process import TunnelProcess

from tests.helpers import fake_cloudflared

FAKE = [sys.executable, fake_cloudflared.__file__]
URL = ["--url", "http://127.0.0.1:9"]


def _about(folder: Path) -> dict:
    until = time.monotonic() + 20
    while not (folder / "about.json").exists():
        assert time.monotonic() < until
        time.sleep(0.02)
    return json.loads((folder / "about.json").read_text())


def _gone(pid: int) -> bool:
    try:
        psutil.Process(pid).wait(15)
    except psutil.NoSuchProcess:
        return True
    except psutil.TimeoutExpired:
        return False
    return True


async def test_lines_arrive_and_stopping_ends_the_program(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "secret")
    monkeypatch.setenv("TUNNEL_URL", "http://127.0.0.1:1")
    lines = []
    process = TunnelProcess([*FAKE, str(tmp_path), *URL], lines.append)
    about = await asyncio.to_thread(_about, tmp_path)
    assert process.running
    names = {name.upper() for name in about["env"]}
    assert "PATH" in names and not {"OPENAI_API_KEY", "TUNNEL_URL"} & names
    await process.stop()
    assert not process.running and _gone(about["pid"])
    assert any("Registered" in line for line in lines)
    await process.stop()


async def test_a_program_that_ends_is_noticed(tmp_path):
    process = TunnelProcess([*FAKE, str(tmp_path), *URL], lambda line: None)
    await asyncio.to_thread(_about, tmp_path)
    (tmp_path / "end").touch()
    await asyncio.wait_for(process.wait_ended(), 15)
    assert not process.running


async def test_a_program_that_does_not_exist_is_an_end_with_a_reason(tmp_path):
    lines = []
    process = TunnelProcess([str(tmp_path / "nothing")], lines.append)
    await asyncio.wait_for(process.wait_ended(), 15)
    assert "tunnel program not started" in lines[-1]


async def test_killing_the_owner_ends_the_program(tmp_path):
    process = TunnelProcess([*FAKE, str(tmp_path), *URL], lambda line: None)
    about = await asyncio.to_thread(_about, tmp_path)
    owner = psutil.Process(about["pid"]).parent()
    if "fake_cloudflared" in " ".join(owner.cmdline()[:2]):
        owner = owner.parent()  # A virtual environment starts its Python twice.
    owner.kill()
    await asyncio.wait_for(process.wait_ended(), 15)
    assert await asyncio.to_thread(_gone, about["pid"])


def test_a_crash_of_kt_ends_the_program(tmp_path):
    script = textwrap.dedent(f"""
        import asyncio, os, pathlib, time
        from kohakuterrarium.serving.tunnel.process import TunnelProcess
        async def main():
            TunnelProcess({[*FAKE, str(tmp_path), *URL]!r}, lambda line: None)
            while not pathlib.Path({str(tmp_path / "about.json")!r}).exists():
                await asyncio.sleep(0.02)
            os._exit(9)
        asyncio.run(main())
        """)
    ended = subprocess.run([sys.executable, "-c", script], timeout=60)
    assert ended.returncode == 9
    assert _gone(_about(tmp_path)["pid"])


@pytest.mark.parametrize("name", ["Path", "SystemRoot", "HTTPS_PROXY", "https_proxy"])
def test_what_a_program_needs_is_passed(name):
    env = {name: "x", "KT_HOST_TOKEN": "secret", "NO_TLS_VERIFY": "1"}
    assert passed_environment(env) == {name: "x"}
