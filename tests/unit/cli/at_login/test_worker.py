"""``kt lab-client --at-login``: on, off and how it stands."""

import asyncio
import json
import os
import signal
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
import yaml

from kohakuterrarium.api.node import make_node
from kohakuterrarium.cli import lab_client
from kohakuterrarium.cli.at_login import entries, worker
from kohakuterrarium.cli.at_login.worker import OFFER, LoginStart, remove_entries_of
from kohakuterrarium.cli.commands import build_parser
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from tests.helpers.lab_sockets import address_of
from tests.helpers.waiting import wait_until

HOST = "ws://127.0.0.1:18777"


@pytest.fixture(params=["win32", "darwin"])
def system(request, monkeypatch):
    """Both systems with entries, wherever the test runs."""
    kind = {"win32": entries.RunKey, "darwin": entries.LaunchAgents}[request.param]
    monkeypatch.setattr(worker, "login_entries", kind)
    # The folder of a test has a long path.
    monkeypatch.setattr(entries, "LONGEST_COMMAND", 2000)
    return kind()


def _kt(*words: str) -> int:
    return lab_client.lab_client_cli(build_parser().parse_args(words))


@pytest.fixture(autouse=True)
def _own_environment(monkeypatch):
    """The command names its folder in the environment of its process."""
    monkeypatch.setenv("KT_CONFIG_DIR", os.environ["KT_CONFIG_DIR"])


def _on(home: Path, *more: str) -> int:
    words = ("--host", HOST, "--token", "s3cret-token", "--name", "gpu")
    return _kt("lab-client", "--home-dir", str(home), *words, "--at-login", "on", *more)


def test_on_says_so_and_off_removes_only_its_own(system, tmp_path, capsys):
    one, two = tmp_path / "工作 區", tmp_path / "two"
    assert _kt("lab-client", "--home-dir", str(one), "--at-login") == 0
    assert capsys.readouterr().out.startswith("off: ")
    assert system.names() == [] and not (one / "at-login").exists()

    assert _on(one) == 0 and _on(two) == 0
    assert f"on: the worker of {one.resolve()} starts" in capsys.readouterr().out
    assert len(system.names()) == 2
    program, script = system.read(LoginStart(one).name)
    assert Path(program).stem.startswith("python")
    assert Path(script) == one.resolve() / "at-login" / "keeper.py"

    assert _kt("client", "--home-dir", str(one), "--at-login", "off") == 0
    assert capsys.readouterr().out.startswith("off: ")
    assert system.names() == [LoginStart(two).name]
    assert not (one / "at-login" / "start.json").exists()
    assert _kt("lab-client", "--home-dir", str(one), "--at-login", "off") == 0
    assert system.names() == [LoginStart(two).name]


def test_the_token_is_in_the_settings_file_alone(system, tmp_path, login_registry):
    home = tmp_path / "w"
    home.mkdir()
    (home / "client.yaml").write_text("mine: 1\nhost_url: ws://old\n", encoding="utf-8")
    assert _on(home, "--session-dir", str(tmp_path / "s")) == 0
    kept = yaml.safe_load((home / "client.yaml").read_text(encoding="utf-8"))
    assert kept == {
        "mine": 1,
        "host_url": HOST,
        "host_token": "s3cret-token",
        "client_name": "gpu",
        "session_dir": str(tmp_path / "s"),
        "heartbeat_interval": 5.0,
        "log_level": "INFO",
    }
    if os.name == "posix":
        assert (home / "client.yaml").stat().st_mode & 0o077 == 0
    holders = [
        path.name
        for path in tmp_path.rglob("*")
        if path.is_file() and b"s3cret-token" in path.read_bytes()
    ]
    assert holders == ["client.yaml"]
    assert "s3cret-token" not in repr(login_registry.keys)


def test_on_without_an_address_changes_nothing(system, tmp_path, capsys):
    assert _kt("lab-client", "--home-dir", str(tmp_path), "--at-login", "on") == 2
    assert "--host (or KT_HOST_URL)" in capsys.readouterr().err
    assert system.names() == [] and not (tmp_path / "at-login").exists()


def test_an_entry_that_points_to_nothing_is_named(system, tmp_path, capsys):
    assert _on(tmp_path) == 0
    start = LoginStart(tmp_path)
    gone = str(tmp_path / "old kt" / "python")
    system.write(start.name, [gone, system.read(start.name)[1]])
    capsys.readouterr()
    assert _kt("lab-client", "--home-dir", str(tmp_path), "--at-login") == 0
    assert f"points to nothing: {gone} is not there" in capsys.readouterr().out
    assert gone in start.note_for_terminal()
    assert _on(tmp_path) == 0
    assert capsys.readouterr().out.startswith("on: ")


def test_a_worker_started_by_hand_hears_of_it_once(system, tmp_path):
    start = LoginStart(tmp_path)
    assert [start.note_for_terminal() for _ in range(2)] == [OFFER, ""]
    start.on({}, {})
    assert start.note_for_terminal() == ""


def test_the_runtime_of_an_installer_is_started_by_its_launcher(
    system, tmp_path, monkeypatch
):
    monkeypatch.setenv("KT_PYTHON", "\\\\?\\C:\\kt\\python.exe")
    monkeypatch.setenv("KT_BOOTSTRAP_DIR", "\\\\?\\C:\\kt\\bootstrap")
    assert _on(tmp_path) == 0
    order = json.loads((tmp_path / "at-login" / "start.json").read_text("utf-8"))
    assert order["command"][:4] == [
        "C:\\kt\\python.exe",
        "-m",
        "kohakuterrarium.launcher",
        "lab-client",
    ]
    assert order["env"]["PYTHONPATH"] == "C:\\kt\\bootstrap"
    assert "KT_HOST_TOKEN" in order["without"]


def test_an_install_that_goes_takes_its_entries_along(system, tmp_path):
    home = tmp_path / "runtime"
    system.write("com.kohaku.terrarium.worker.in", [str(home / "python"), "k"])
    system.write("com.kohaku.terrarium.worker.out", [str(tmp_path / "python"), "k"])
    assert remove_entries_of([home]) == 1
    assert system.names() == ["com.kohaku.terrarium.worker.out"]


def test_linux_is_told_about_the_systemd_unit(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(worker, "login_entries", lambda: None)
    assert _on(tmp_path) == 2
    assert "kt service install --client" in capsys.readouterr().out
    assert not (tmp_path / "at-login").exists()


@asynccontextmanager
async def _host(folder: Path):
    """A host that lets every worker in: its address, workers and shown tokens."""
    tokens = []

    async def let_in(token):
        tokens.append(token)
        return host

    node = make_node(folder)
    host = await node.open()
    door = Door(WebSocketTransport(), let_in)
    await door.open("127.0.0.1", 0)
    try:
        yield address_of(door), node.service.connected_nodes, tokens
    finally:
        await door.close()
        await node.stop()


async def test_the_offer_comes_after_the_first_join_in_a_terminal(
    system, tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "w"))
    async with _host(tmp_path / "sessions") as (address, _workers, _tokens):
        words = ["lab-client", "--host", address, "--token", "t", "--name", "gpu"]
        args = build_parser().parse_args(words)
        seen = []
        for terminal in (False, True, True):
            monkeypatch.setattr(sys.stdout, "isatty", lambda t=terminal: t)
            running = asyncio.create_task(lab_client._run_worker(args))
            shown = ""
            while "connected to" not in shown:
                assert not running.done(), await running
                await asyncio.sleep(0.05)
                shown += capsys.readouterr().out
            running.cancel()
            await running
            seen.append(OFFER in shown + capsys.readouterr().out)
    assert seen == [False, True, False]


async def test_what_the_entry_starts_joins_the_host(system, tmp_path, monkeypatch):
    home = tmp_path / "工作 區"
    monkeypatch.setenv("KT_CLIENT_NAME", "another")
    async with _host(tmp_path / "sessions") as (address, workers, tokens):
        monkeypatch.setattr(sys.modules[__name__], "HOST", address)
        assert _on(home) == 0
        start = LoginStart(home)
        process = subprocess.Popen(
            system.read(start.name), start_new_session=os.name == "posix"
        )
        try:
            await wait_until(lambda: "gpu" in workers(), timeout=50)
            assert set(tokens) == {"s3cret-token"}
            assert start.running() > 0
        finally:
            await asyncio.to_thread(_end, process)


def _end(process: subprocess.Popen) -> None:
    """End a started keeper and its worker."""
    if sys.platform == "win32":
        kill = ["taskkill", "/PID", str(process.pid), "/T", "/F"]
        subprocess.run(kill, capture_output=True)
    else:
        os.killpg(process.pid, signal.SIGKILL)
    process.wait()
