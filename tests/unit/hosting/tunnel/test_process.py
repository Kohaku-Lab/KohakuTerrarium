"""A tunnel program lives exactly as long as KT wants it to, whoever ends first."""

import asyncio
import subprocess
import sys
import textwrap
from pathlib import Path

import psutil
import pytest

from kohakuterrarium.hosting.tunnel.owner import passed_environment
from kohakuterrarium.hosting.tunnel.process import TunnelProcess

from tests.helpers.network.fake_tunnel_programs import about as _about
from tests.helpers.network.fake_tunnel_programs import launcher


def _command(folder: Path) -> list[str]:
    config = folder / "config.json"
    config.write_text("{}")
    program = str(launcher(folder, "cloudflared"))
    return [program, "tunnel", "--config", str(config), "--url", "http://127.0.0.1:9"]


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
    process = TunnelProcess(_command(tmp_path), lines.append)
    about = await asyncio.to_thread(_about, tmp_path)
    assert process.running
    names = {name.upper() for name in about["env"]}
    assert "PATH" in names and not {"OPENAI_API_KEY", "TUNNEL_URL"} & names
    await process.stop()
    assert not process.running and _gone(about["pid"])
    assert any("Registered" in line for line in lines)
    await process.stop()


async def test_a_program_that_ends_is_noticed(tmp_path):
    process = TunnelProcess(_command(tmp_path), lambda line: None)
    await asyncio.to_thread(_about, tmp_path)
    (tmp_path / "end").touch()
    await asyncio.wait_for(process.wait_ended(), 15)
    assert not process.running


async def test_a_program_that_does_not_exist_is_an_end_with_a_reason(tmp_path):
    lines = []
    process = TunnelProcess([str(tmp_path / "nothing")], lines.append)
    await asyncio.wait_for(process.wait_ended(), 15)
    assert "tunnel program not started" in lines[-1]


async def test_a_program_that_opens_a_browser_leaves_it_open(tmp_path):
    script = tmp_path / "opens.py"
    script.write_text(
        "import subprocess, sys, pathlib, time\n"
        "null = subprocess.DEVNULL\n"
        "wait = [sys.executable, '-c', 'import time; time.sleep(30)']\n"
        "child = subprocess.Popen(wait, stdin=null, stdout=null, stderr=null)\n"
        "print(child.pid, file=sys.stderr, flush=True)\n"
        "time.sleep(30)\n"
    )
    lines = []
    command = [sys.executable, str(script)]
    process = TunnelProcess(command, lines.append, opens_browser=True)
    async with asyncio.timeout(20):
        while not lines:
            await asyncio.sleep(0.02)
    await process.stop()
    browser = psutil.Process(int(lines[0]))
    assert browser.is_running()
    browser.kill()


async def test_killing_the_owner_ends_the_program(tmp_path):
    process = TunnelProcess(_command(tmp_path), lambda line: None)
    about = await asyncio.to_thread(_about, tmp_path)
    owner = psutil.Process(about["pid"]).parent()
    # A launcher and the Python of a virtual environment come between the two.
    while "kohakuterrarium.hosting.tunnel.owner" not in " ".join(owner.cmdline()):
        owner = owner.parent()
    owner.kill()
    await asyncio.wait_for(process.wait_ended(), 15)
    assert await asyncio.to_thread(_gone, about["pid"])


def test_a_crash_of_kt_ends_the_program(tmp_path):
    script = textwrap.dedent(f"""
        import asyncio, os, pathlib, time
        from kohakuterrarium.hosting.tunnel.process import TunnelProcess
        async def main():
            TunnelProcess({_command(tmp_path)!r}, lambda line: None)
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
    env = {name: "http://x", "KT_HOST_TOKEN": "secret", "NO_TLS_VERIFY": "1"}
    passed = passed_environment(env)
    assert passed[name] == "http://x"
    assert {key.upper() for key in passed} <= {name.upper(), "NO_PROXY"}
