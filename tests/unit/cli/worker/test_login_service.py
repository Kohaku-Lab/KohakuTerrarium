"""``kt service --client`` on Windows and macOS."""

import argparse
import asyncio
import json
import os
import signal
import sys
from pathlib import Path

import pytest

from kohakuterrarium.cli.commands import build_parser
from kohakuterrarium.cli.uninstall import command as uninstall
from kohakuterrarium.cli.worker import lab_client
from kohakuterrarium.cli.worker import service
from kohakuterrarium.cli.worker.login_service import login_note
from kohakuterrarium.hosting.at_login import worker
from kohakuterrarium.hosting.at_login.worker import LoginStart, installed
from tests.helpers.system.login_starts import SYSTEMS, open_host, use_system
from tests.helpers.waiting import wait_until

HOST = ("--host-url", "ws://127.0.0.1:18777", "--host-token", "t")


@pytest.fixture(params=sorted(SYSTEMS))
def system(request, monkeypatch):
    return use_system(monkeypatch, request.param)


@pytest.fixture
def started(monkeypatch):
    """The folders of the workers that would run now."""
    homes = []
    monkeypatch.setattr(LoginStart, "start", lambda start: homes.append(start.home))
    return homes


def _service(command: str, *words: str) -> int:
    parsed = build_parser().parse_args(["service", command, "--client", *words])
    return service.service_cli(parsed)


def test_install_status_and_uninstall(system, started, tmp_path, capsys):
    below = ("--home-dir", str(tmp_path / "工作 區"))
    assert _service("status") == 0
    assert "No worker of this user starts at login." in capsys.readouterr().out

    assert _service("install", "--name", "a", *below, *HOST) == 0
    assert _service("install", "--name", "b", *below, *HOST) == 0
    out = capsys.readouterr().out
    assert "'a' runs now, and again whenever you log in" in out
    assert started == [(tmp_path / "工作 區" / name).resolve() for name in "ab"]
    assert LoginStart(started[0]).settings() == {
        "host_url": "ws://127.0.0.1:18777",
        "host_token": "t",
        "client_name": "a",
    }

    assert _service("uninstall") == 2
    assert "name one with --name" in capsys.readouterr().err
    assert _service("uninstall", "--name", "a") == 0
    out = capsys.readouterr().out
    assert "'a' does not start at login any more." in out and str(started[0]) in out
    assert _service("status") == 0
    assert capsys.readouterr().out.startswith("b: starts at login, not running")
    assert [start.worker for start in installed()] == ["b"]
    assert _service("uninstall") == 0
    assert installed() == []


def test_a_worker_keeps_its_folder_and_another_gets_its_own(system, started):
    own = Path(os.environ["KT_CONFIG_DIR"]).resolve()
    assert _service("install", "--name", "a", *HOST) == 0
    assert _service("install", "--name", "b", *HOST) == 0
    assert _service("install", "--name", "a", "--host-token", "new") == 0
    assert started == [own, own.with_name(own.name + "-workers") / "b", own]
    settings = LoginStart(own).settings()
    assert (settings["host_token"], settings["host_url"]) == ("new", HOST[1])


def test_install_needs_an_address_and_a_token(
    system, started, tmp_path, monkeypatch, capsys
):
    # On Linux the files of a service of the whole computer are written here.
    monkeypatch.chdir(tmp_path)
    assert _service("install", *HOST[:2]) == 2
    assert "--host-token is needed" in capsys.readouterr().err
    assert _service("install", "--no-install", *HOST) == 0
    assert started == [] and installed() == []


def test_status_names_what_is_gone(system, started, tmp_path, capsys):
    assert _service("install", "--name", "a", *HOST) == 0
    (start,) = installed()
    gone = str(tmp_path / "old" / "python")
    system.write(start.name, [gone, system.read(start.name)[1]])
    capsys.readouterr()
    assert _service("status", "--name", "a") == 0
    assert f"points to nothing, {gone} is not there" in capsys.readouterr().out
    assert gone in login_note("a")


def test_a_worker_started_by_hand_hears_of_it_once(system, started):
    assert "kt service install --client --name gpu" in login_note("gpu")
    assert login_note("gpu") == ""


@pytest.mark.parametrize("folder", ["gpu", "other"])
def test_the_offer_names_the_folder_of_the_worker(
    system, monkeypatch, tmp_path, folder
):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "w" / folder))
    note = login_note("gpu", home_given=True)
    assert (f'--home-dir "{tmp_path / "w"}"' in note) is (folder == "gpu")
    assert ("kt service install" in note) is (folder == "gpu")


def test_the_offer_comes_after_a_join_in_a_terminal(
    system, tmp_path, monkeypatch, capsys
):
    seen, on_ctrl_c = [], signal.getsignal(signal.SIGINT)

    async def join(address: str, terminal: bool) -> None:
        words = ["client", "--host", address, "--token", "t", "--name", "gpu"]
        args = build_parser().parse_args(words)
        monkeypatch.setattr(sys.stdout, "isatty", lambda: terminal)
        running = asyncio.create_task(lab_client._run_worker(args))
        shown = ""
        while "connected to" not in shown:
            assert not running.done(), await running
            await asyncio.sleep(0.05)
            shown += capsys.readouterr().out
        running.cancel()
        await running
        seen.append("kt service install" in shown + capsys.readouterr().out)

    async def joins() -> None:
        async with open_host(tmp_path / "sessions") as (address, _service, _tokens):
            for terminal in (False, True, True):
                await join(address, terminal)

    asyncio.run(joins())
    assert seen == [False, True, False]
    # Another Ctrl+C while the process ends does not go to the loop that is closed.
    assert signal.getsignal(signal.SIGINT) is on_ctrl_c


async def test_an_installed_worker_joins_and_an_uninstalled_one_leaves(
    tmp_path, monkeypatch
):
    use_system(monkeypatch, sys.platform if sys.platform in SYSTEMS else "darwin")
    monkeypatch.setenv("KT_CLIENT_NAME", "another")
    async with open_host(tmp_path / "sessions") as (address, host, tokens):
        words = ("--name", "gpu", "--home-dir", str(tmp_path / "工作 區"))
        host_words = ("--host-url", address, "--host-token", "s3cret")
        try:
            installing = asyncio.to_thread(_service, "install", *words, *host_words)
            assert await installing == 0
            await wait_until(lambda: "gpu" in host.connected_nodes(), timeout=50)
            assert set(tokens) == {"s3cret"}
            (start,) = installed()
            assert start.running() > 0
        finally:
            assert await asyncio.to_thread(_service, "uninstall", "--name", "gpu") == 0
        await wait_until(lambda: "gpu" not in host.connected_nodes(), timeout=20)
        await wait_until(lambda: start.running() == 0, timeout=10)
        assert installed() == []


def test_self_uninstall_names_the_workers_it_takes_out(
    system, started, tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    for name in ("mine", "other"):
        assert _service("install", "--name", name, *HOST) == 0
    other = next(start for start in installed() if start.worker == "other")
    program = [str(tmp_path / "another-kt" / "python")]
    system.write(other.name, [*program, system.read(other.name)[1]])
    order = {**other.order(), "command": program}
    other.order_file.write_text(json.dumps(order), encoding="utf-8")
    capsys.readouterr()

    args = argparse.Namespace(purge=False, yes=True)
    assert uninstall.self_uninstall_cli(args) == 0
    said = capsys.readouterr().out
    assert "worker mine at login" in said and "worker other" not in said
    assert [start.worker for start in installed()] == ["other"]


def test_linux_keeps_its_units(monkeypatch):
    monkeypatch.setattr(service, "login_entries", lambda: None)
    asked = []
    monkeypatch.setattr(service, "_require_linux", lambda: None)
    monkeypatch.setattr(service, "_systemctl", lambda *words: asked.append(words) or 0)
    assert _service("status") == 0
    assert asked == [("status", "kohakuterrarium-client@worker-1.service")]
    monkeypatch.setattr(worker, "login_entries", lambda: None)
    assert installed() == []
