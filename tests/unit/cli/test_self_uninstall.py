"""``kt self-uninstall`` when something refuses."""

import argparse
import json
import os
import subprocess
import sys

import pytest

from kohakuterrarium.cli.uninstall import command, commands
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
