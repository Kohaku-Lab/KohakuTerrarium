"""``kt self-uninstall`` when something refuses."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from kohakuterrarium.cli.uninstall import command, commands
from kohakuterrarium.cli.uninstall import open as open_now
from kohakuterrarium.hosting.installs.shims import apply_plan, build_plan, shim_path
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.platform import user_path
from kohakuterrarium.utils.process.identity import identity


@pytest.fixture
def kt(tmp_path, monkeypatch):
    """The ``kt`` command that starts this Python."""
    monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setattr(command, "remove_later", lambda paths, _: _delete(paths))
    apply_plan(build_plan(runtime=(sys.executable, str(tmp_path / "bootstrap"))))
    return shim_path(build_plan(), "kt")


def _delete(paths):
    for path in paths:
        os.unlink(path)


def _uninstall(purge: bool = False) -> int:
    return command.self_uninstall_cli(argparse.Namespace(purge=purge, yes=True))


def test_a_path_that_cannot_be_changed_does_not_stop_the_rest(kt, monkeypatch, capsys):
    user_path.add_to_user_path(kt.parent)

    def refuse(_folder):
        raise PermissionError("denied")

    monkeypatch.setattr(commands, "remove_from_user_path", refuse)
    assert _uninstall() == 0
    assert not kt.exists()
    said = capsys.readouterr()
    assert "denied" in said.err and "pip uninstall" in said.out


@pytest.mark.parametrize("purge", [False, True])
def test_nothing_goes_while_the_server_does_not_end(kt, monkeypatch, purge):
    """Deleted under a running server, the folder would come back half empty."""
    state = config_path() / "run" / "web.json"
    state.parent.mkdir(parents=True)
    state.write_text(json.dumps({"python": sys.executable}), encoding="utf-8")
    monkeypatch.setattr(command, "serve_stop_cli", lambda _args: 1)
    assert _uninstall(purge) == 1
    assert state.exists() and kt.exists()


def test_a_program_that_got_the_servers_id_survives(kt):
    """The server ended without cleaning up, and its id went to something else."""
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    record = {"pid": child.pid, "process": identity(os.getpid())}
    state = config_path() / "run" / "web.json"
    state.parent.mkdir(parents=True)
    state.write_text(json.dumps({"python": sys.executable, **record}), encoding="utf-8")
    try:
        assert _uninstall() == 0
        assert child.poll() is None and not kt.exists()
    finally:
        child.kill()
        child.wait()


@pytest.mark.parametrize(
    ("began", "named"),
    [
        # A KT (20) started this command (30), and another one (40) started a third (50).
        ({10: 1, 20: 2, 30: 3, 40: 4, 50: 5}, [40]),
        # What started them has ended, and the two have its ids since then.
        ({10: 1, 20: 9, 30: 3, 40: 9, 50: 5}, [20, 40, 50]),
        # Not every system tells when a process began.
        ({}, [40]),
    ],
)
def test_an_open_kt_is_named_whatever_id_it_got(monkeypatch, began, named):
    """Fault: the id of a process that has ended was given to a KT, which counted as
    what had started this command, or another KT."""
    kt = f'"{sys.executable}" "{os.path.join("bin", "kt")}" run'
    started = {10: (1, "shell"), 20: (10, kt), 30: (20, kt), 40: (10, kt), 50: (40, kt)}
    lines = [
        f"{pid} {parent} {began.get(pid, 0)} {line}"
        for pid, (parent, line) in started.items()
    ]
    monkeypatch.setattr(open_now, "every_process", lambda: lines)
    monkeypatch.setattr(open_now.os, "getpid", lambda: 30)
    assert open_now.still_open() == named


@pytest.mark.skipif(sys.platform != "win32", reason="elsewhere the files go at once")
def test_what_is_in_use_goes_once_the_command_has_ended(tmp_path):
    """Nobody sees what a script without a window says when it fails."""
    home = tmp_path / "a home of O'Hara"
    release, sessions = home / "runtime/versions", home / "sessions"
    (release / "3.0.0").mkdir(parents=True)
    (release / "3.0.0/manifest.json").write_text("{}")
    (home / "runtime/active").write_text("3.0.0")
    sessions.mkdir()
    command = f"""
from pathlib import Path
from kohakuterrarium.cli.uninstall.later import remove_later
home = Path({str(home)!r})
remove_later([home / "runtime/versions", home / "runtime/active", home / "gone"],
             [home / "runtime", home / "sessions", home])
held = open(home / "runtime/versions/3.0.0/manifest.json")
"""
    # the command waits for the process that started it, too, which is the launcher
    launcher = "import subprocess, sys; subprocess.run([sys.executable, '-c', sys.argv[1]], check=True)"
    local = tmp_path / "local"
    env = {**os.environ, "KT_CONFIG_DIR": str(home), "LOCALAPPDATA": str(local)}
    # started in a folder that has another program under the name of one of Windows
    shell = tmp_path / "started in/powershell.exe"
    shell.parent.mkdir()
    shutil.copy(Path(os.environ["SYSTEMROOT"]) / "System32/whoami.exe", shell)
    env.pop("NODEFAULTCURRENTDIRECTORYINEXEPATH", None)  # some tools set it
    start = [sys.executable, "-c", launcher, command]
    subprocess.run(start, env=env, cwd=shell.parent, check=True)
    until = time.monotonic() + 30
    while home.exists() and time.monotonic() < until:
        time.sleep(0.05)
    assert not home.exists() and not list(local.rglob("removing"))
