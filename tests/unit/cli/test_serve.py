"""Tests for managed web-daemon CLI lifecycle."""

import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import mock_open

import pytest

from kohakuterrarium.cli import self_uninstall, serve, serve_on_demand
from kohakuterrarium.cli.parser.server import add_serve_subparser
from kohakuterrarium.utils.process_identity import Match, identity


class TestServeLifecycle:
    def test_a_restart_keeps_what_the_server_was_started_with(
        self, monkeypatch, tmp_path
    ) -> None:
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("KT_SERVER_RUN_DIR", str(tmp_path / "run"))
        spawned = []

        def spawn(host, port, dev, log_level, **more):
            home = os.environ["KT_CONFIG_DIR"]
            spawned.append((host, port, dev, log_level, *more.values(), home))
            return 999_999_999

        monkeypatch.setattr(serve, "_spawn_server_process", spawn)
        monkeypatch.setattr(serve, "_wait_until_bound", lambda _pid: "bound")
        parser = argparse.ArgumentParser()
        add_serve_subparser(parser.add_subparsers(dest="command"))

        def run(line: str) -> tuple:
            os.environ["KT_CONFIG_DIR"] = str(tmp_path)
            assert serve.serve_cli(parser.parse_args(["serve", *line.split()])) == 0
            return spawned[-1]

        home = tmp_path / "elsewhere"
        lab = (
            f"--mode lab-host --lab-bind 0.0.0.0:8100 --lab-token t0 --home-dir {home}"
        )
        first = run(f"start --host 0.0.0.0 --port 9000 --log-level DEBUG {lab}")
        assert first[:4] == ("0.0.0.0", 9000, False, "DEBUG")
        assert first[4:] == ("lab-host", "0.0.0.0:8100", "t0", str(home))
        assert run("restart") == first
        assert run("restart --port 9001") == (first[0], 9001, *first[2:])
        assert run("restart --host 127.0.0.1")[:2] == ("127.0.0.1", 9001)

        # A file of settings that changed meanwhile counts, for it was not given.
        assert run("stop") and run("start")[:2] == ("127.0.0.1", 8001)
        (tmp_path / "host.yaml").write_text("http: {port: 8123}\n", encoding="utf-8")
        assert run("restart")[1] == 8123
        (tmp_path / "host.yaml").write_text("http: {port: 8124}\n", encoding="utf-8")
        assert run("restart")[1] == 8124

    @pytest.mark.parametrize(
        ("flag", "yaml_value", "expected"),
        [
            (False, None, None),
            (True, None, "0"),
            (False, "false", "0"),
            (False, "true", None),
        ],
    )
    def test_no_resume_reaches_the_server_through_the_environment(
        self, monkeypatch, tmp_path, flag, yaml_value, expected
    ) -> None:
        monkeypatch.delenv("KT_AUTO_RESUME", raising=False)
        if yaml_value is not None:
            (tmp_path / "host.yaml").write_text(
                f"auto_resume: {yaml_value}\n", encoding="utf-8"
            )
            monkeypatch.setenv("KT_CONFIG_FILE", str(tmp_path / "host.yaml"))
        ran = []
        monkeypatch.setattr(serve, "run_server_internal", lambda a: ran.append(a) or 0)
        monkeypatch.setattr(serve, "enable_stderr_logging", lambda _level: None)
        parser = argparse.ArgumentParser()
        add_serve_subparser(parser.add_subparsers(dest="command"))
        argv = ["serve", "start", "-f"] + (["--no-resume"] if flag else [])
        assert serve.serve_start_cli(parser.parse_args(argv)) == 0
        assert ran and serve.os.environ.get("KT_AUTO_RESUME") == expected

    def test_spawn_closes_parent_log_handle_on_success_and_failure(
        self, monkeypatch, tmp_path
    ) -> None:
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))

        opened = mock_open()
        monkeypatch.setattr("builtins.open", opened)
        monkeypatch.setattr(
            serve.subprocess,
            "Popen",
            lambda *_args, **_kwargs: SimpleNamespace(pid=123),
        )

        assert serve._spawn_server_process("127.0.0.1", 8001, False, "INFO") == 123
        assert opened.return_value.close.call_count == 1

        opened.reset_mock()

        def _fail(*_args, **_kwargs):
            raise OSError("spawn failed")

        monkeypatch.setattr(serve.subprocess, "Popen", _fail)

        with pytest.raises(OSError, match="spawn failed"):
            serve._spawn_server_process("127.0.0.1", 8001, False, "INFO")
        assert opened.return_value.close.call_count == 1

    def test_run_files_follow_the_config_dir(self, monkeypatch, tmp_path) -> None:
        monkeypatch.delenv("KT_SERVER_RUN_DIR", raising=False)
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
        serve._write_started_state(
            pid=7, host="127.0.0.1", port=8001, dev=False, log_level="INFO"
        )
        assert (tmp_path / "home" / "run" / "web.pid").read_text() == "7"
        assert serve._load_state()["log_path"] == str(
            tmp_path / "home" / "run" / "web.log"
        )

    def test_home_dir_moves_the_data_and_not_the_run_files(
        self, monkeypatch, tmp_path
    ) -> None:
        monkeypatch.setenv("KT_SERVER_RUN_DIR", "")
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "caller"))
        seen = {}

        def spawn(*_args, **_kwargs):
            seen.update(config=serve.os.environ["KT_CONFIG_DIR"], run=serve.pid_path())
            return 7

        monkeypatch.setattr(serve, "_spawn_server_process", spawn)
        monkeypatch.setattr(serve, "_wait_until_bound", lambda _pid: "bound")
        parser = argparse.ArgumentParser()
        add_serve_subparser(parser.add_subparsers(dest="command"))
        args = parser.parse_args(
            ["serve", "start", "--home-dir", str(tmp_path / "data")]
        )
        assert serve.serve_start_cli(args) == 0
        assert seen == {
            "config": str(tmp_path / "data"),
            "run": tmp_path / "caller" / "run" / "web.pid",
        }

    def test_start_and_status_repeat_the_servers_notes(
        self, monkeypatch, tmp_path, capsys
    ) -> None:
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        serve._save_state({"pid": 7, "url": "http://127.0.0.1:1", "notes": ["WARNING"]})
        serve.pid_path().write_text("7", encoding="utf-8")
        monkeypatch.setattr(serve, "match", lambda *_args: Match.SAME)
        assert serve.serve_status_cli() == 0
        assert "WARNING" in capsys.readouterr().out


def _hours_ago(hours):
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()


@pytest.fixture
def process(monkeypatch, tmp_path):
    """A running process; the state file of ``record`` names its id."""
    monkeypatch.delenv("KT_SERVER_RUN_DIR", raising=False)
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    child.record = lambda **fields: serve._save_state(
        {"pid": child.pid, "url": "http://127.0.0.1:1", **fields}
    )
    yield child
    child.kill()
    child.wait()


def _stop(timeout=10.0):
    return serve.serve_stop_cli(argparse.Namespace(timeout=timeout))


class TestRecordedServer:
    """What a state file's process id may still name after a crash or a reboot."""

    # The server ended without cleaning up, and its id went to ``process``.
    REUSED = [
        lambda: {"process": identity(os.getpid()), "started_at": _hours_ago(0)},
        lambda: {"started_at": _hours_ago(5)},
    ]

    @pytest.mark.parametrize("state", REUSED, ids=["identity", "previous release"])
    def test_a_program_that_got_the_servers_id_survives(
        self, monkeypatch, capsys, process, state
    ):
        process.record(**state())
        assert serve.serve_status_cli() == 1
        out = capsys.readouterr().out
        assert "ended without notice" in out and "belongs to another process" in out

        assert _stop() == 0
        out = capsys.readouterr().out
        assert "left alone" in out and "is not running" in out
        assert not serve.state_path().exists()

        spawned = []
        monkeypatch.setattr(
            serve, "_spawn_server_process", lambda *_a, **_k: spawned.append(1) or 7
        )
        monkeypatch.setattr(serve, "_wait_until_bound", lambda _pid: "bound")
        parser = argparse.ArgumentParser()
        add_serve_subparser(parser.add_subparsers(dest="command"))
        for command in ("start", "restart"):
            process.record(**state())
            assert serve.serve_cli(parser.parse_args(["serve", command])) == 0
            assert "left alone" in capsys.readouterr().out
        assert len(spawned) == 2

        process.record(python=sys.executable, **state())
        monkeypatch.setattr(self_uninstall, "_targets", lambda _purge: [])
        monkeypatch.setattr(self_uninstall, "_server_from", lambda _targets: True)
        monkeypatch.setattr(self_uninstall, "_our_shims", lambda: [])
        monkeypatch.setattr(self_uninstall, "_remove_later", lambda _paths: None)
        monkeypatch.setattr(self_uninstall, "shims_uninstall", lambda: None)
        uninstall = argparse.Namespace(purge=False, yes=True)
        assert self_uninstall.self_uninstall_cli(uninstall) == 0
        assert process.poll() is None

    @pytest.mark.parametrize("run", ["usual", "own"])
    def test_home_dir_finds_the_server_of_that_folder(
        self, monkeypatch, capsys, process, tmp_path, run
    ):
        """Its record is where it was started from, or in the folder itself."""
        usual, own, third = (str(tmp_path / n) for n in ("usual", "own", "third"))
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / run))
        process.record(process=identity(process.pid), home=own)
        parser = argparse.ArgumentParser()
        add_serve_subparser(parser.add_subparsers(dest="command"))

        def kt(*words):
            monkeypatch.setenv("KT_CONFIG_DIR", usual)
            monkeypatch.setenv("KT_SERVER_RUN_DIR", "")
            return serve.serve_cli(parser.parse_args(["serve", *words]))

        assert kt("status", "--home-dir", own) == 0
        assert str(process.pid) in capsys.readouterr().out
        assert kt("stop", "--home-dir", third) == 0
        assert process.poll() is None, "the server of another folder"
        assert kt("stop", "--home-dir", own) == 0
        assert process.wait(10) is not None

    def test_two_starts_at_once_make_one_server(self, monkeypatch, process):
        spawned = []

        def spawn(*_args, **_kwargs):
            spawned.append(1)
            return process.pid

        monkeypatch.setattr(serve, "_spawn_server_process", spawn)
        monkeypatch.setattr(serve, "_wait_until_bound", lambda _pid: "bound")
        parser = argparse.ArgumentParser()
        add_serve_subparser(parser.add_subparsers(dest="command"))
        args = [parser.parse_args(["serve", "start"]) for _ in range(4)]
        with ThreadPoolExecutor(4) as pool:
            assert list(pool.map(serve.serve_cli, args)) == [0] * 4
        assert len(spawned) == 1

    @pytest.mark.parametrize("known", [True, False], ids=["identity", "old release"])
    def test_the_server_itself_is_stopped(self, capsys, process, known):
        state = {"process": identity(process.pid)} if known else {}
        process.record(started_at=_hours_ago(0), **state)
        assert serve.serve_status_cli() == 0
        assert _stop() == 0
        assert process.wait(10) is not None
        assert f"has stopped (process {process.pid})" in capsys.readouterr().out
        assert not serve.state_path().exists()

    @pytest.mark.parametrize("soon", [True, False], ids=["at once", "later"])
    def test_a_stop_says_whose_work_it_ended(self, monkeypatch, capsys, process, soon):
        process.record(process=identity(process.pid))

        def end(*_args):
            process.kill()
            process.wait()

        def ask(state, _pid):
            serve._save_state({**state, "ending": ["alice", "bob"]})
            if soon:
                end()

        monkeypatch.setattr(serve, "_ask_to_end", ask)
        monkeypatch.setattr(serve.time, "sleep", end)
        assert _stop() == 0
        assert capsys.readouterr().out.count("alice, bob") == 1

    def test_an_undecided_process_is_left_alone_and_named(
        self, monkeypatch, capsys, process
    ):
        process.record()
        assert serve.serve_status_cli() == 1
        assert "not clear whether" in capsys.readouterr().out
        assert _stop() == 1
        out = capsys.readouterr().out
        by_hand = "taskkill /PID" if sys.platform == "win32" else "kill"
        assert f"{by_hand} {process.pid}" in out and str(serve.state_path()) in out

        monkeypatch.setattr(serve_on_demand, "_spawn_server_process", None)
        with pytest.raises(RuntimeError, match="Cannot tell whether process"):
            serve_on_demand.ensure_server()
        parser = argparse.ArgumentParser()
        add_serve_subparser(parser.add_subparsers(dest="command"))
        assert serve.serve_cli(parser.parse_args(["serve", "start"])) == 1

        monkeypatch.setattr(self_uninstall, "_targets", lambda _purge: [])
        monkeypatch.setattr(self_uninstall, "_server_from", lambda _targets: True)
        monkeypatch.setattr(self_uninstall, "_our_shims", pytest.fail)
        monkeypatch.setattr(self_uninstall, "shims_uninstall", pytest.fail)
        capsys.readouterr()
        uninstall = argparse.Namespace(purge=False, yes=True)
        assert self_uninstall.self_uninstall_cli(uninstall) == 1
        assert "Nothing was removed" in capsys.readouterr().out
        assert process.poll() is None and serve.state_path().exists()

    def test_the_record_names_the_process(self, process):
        serve._write_started_state(
            pid=process.pid, host="127.0.0.1", port=8001, dev=False, log_level="INFO"
        )
        assert serve._load_state()["process"] == identity(process.pid)
        assert serve._current_runtime()["alive"]
