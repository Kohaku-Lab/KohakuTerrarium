"""``kt serve at-login``: its switch, and the server that a login starts."""

import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from kohakuterrarium.cli.at_login import run, switch
from kohakuterrarium.cli.commands import build_parser
from kohakuterrarium.cli.serve import serve
from kohakuterrarium.hosting.again import STARTS_ANEW
from kohakuterrarium.utils.process.identity import identity
from tests.helpers.system.login_starts import SYSTEMS, use_system


@pytest.fixture(params=sorted(SYSTEMS))
def system(request, monkeypatch):
    return use_system(monkeypatch, request.param)


def _serve(*words: str) -> int:
    return serve.serve_cli(build_parser().parse_args(["serve", *words]))


def test_it_is_off_until_it_is_switched_on(system, capsys):
    assert _serve("at-login") == 0
    assert "does not start at login" in capsys.readouterr().out
    assert system.names(switch.ServerStart.PREFIX) == []

    assert _serve("at-login", "on", "--port", "9000", "--no-resume") == 0
    assert (
        "whenever you log in, with --port 9000 --no-resume" in capsys.readouterr().out
    )
    assert _serve("status") == 0
    assert "KT starts whenever you log in" in capsys.readouterr().out

    assert _serve("at-login", "off") == 0
    assert _serve("at-login", "off") == 0
    assert system.names(switch.ServerStart.PREFIX) == []


def test_the_way_back_names_the_folder(system, monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "usual"))
    where = f"--home-dir {tmp_path / 'own'}"
    assert _serve("at-login", "on", *where.split(maxsplit=1)) == 0
    assert f"kt serve at-login off {where}" in capsys.readouterr().out


def test_a_start_that_points_to_nothing_is_told(system, capsys):
    assert _serve("at-login", "on") == 0
    switch.ServerStart(switch.config_path()).order_file.unlink()
    capsys.readouterr()
    assert _serve("at-login") == 0
    assert "is not there any more" in capsys.readouterr().out
    assert switch.can_be_switched_on()


@pytest.fixture
def server(monkeypatch, tmp_path):
    """What a login starts instead of a server: a process that only waits."""
    monkeypatch.delenv("KT_SERVER_RUN_DIR", raising=False)
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    started = []

    def spawn(*_args, **_more):
        command = [sys.executable, "-c", "import time; time.sleep(120)"]
        started.append(subprocess.Popen(command))
        return started[-1].pid

    monkeypatch.setattr(serve, "_spawn_server_process", spawn)
    monkeypatch.setattr(serve, "_wait_until_bound", lambda _pid: "bound")
    monkeypatch.setattr(run, "STOPPED_WITHIN_SECONDS", 0.5)
    yield started
    for process in started:
        process.kill()
        process.wait()


def _at_login(monkeypatch, meanwhile) -> int:
    """Run it as the login does; ``meanwhile`` happens while the server runs."""
    # Of this module alone: threads of other tests may sleep at any moment.
    clock = SimpleNamespace(
        monotonic=time.monotonic, sleep=lambda _seconds: meanwhile()
    )
    monkeypatch.setattr(run, "time", clock)
    args = build_parser().parse_args(["__serve-at-login"])
    return run.run_at_login(args)


def test_a_stopped_server_stays_stopped_and_a_crashed_one_starts_again(
    server, monkeypatch
):
    def crash():
        server[-1].kill()
        server[-1].wait()

    def stop():
        crash()
        serve._remove_runtime_files()

    def start_anew():
        serve._save_state({**serve._load_state(), "anew": True})
        crash()

    assert _at_login(monkeypatch, crash) == 1
    assert _at_login(monkeypatch, stop) == 0
    # asked for on its page: what the login started starts it at once
    assert _at_login(monkeypatch, start_anew) == STARTS_ANEW
    assert len(server) == 3


def test_a_server_that_runs_already_is_the_one(server, monkeypatch):
    serve.serve_start_cli(build_parser().parse_args(["serve", "start"]))
    serve._save_state({**serve._load_state(), "process": identity(server[0].pid)})
    assert _at_login(monkeypatch, pytest.fail) == 0
    assert len(server) == 1
