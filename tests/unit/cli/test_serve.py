"""Tests for managed web-daemon CLI lifecycle."""

import argparse
from types import SimpleNamespace
from unittest.mock import mock_open

import pytest

from kohakuterrarium.cli import serve


class TestServeLifecycle:
    def test_restart_preserves_home_dir(self, monkeypatch) -> None:
        started = []
        monkeypatch.setattr(serve, "serve_stop_cli", lambda _args: 0)
        monkeypatch.setattr(
            serve, "serve_start_cli", lambda args: started.append(args) or 0
        )
        args = argparse.Namespace(
            timeout=5.0,
            host="127.0.0.1",
            port=8001,
            dev=False,
            log_level="INFO",
            mode="standalone",
            lab_bind="",
            lab_token="",
            home_dir="C:/kt-home",
            foreground=False,
        )

        assert serve.serve_restart_cli(args) == 0
        assert started[0].home_dir == "C:/kt-home"
        assert started[0].no_resume is False
        args.no_resume = True
        assert serve.serve_restart_cli(args) == 0
        assert started[1].no_resume is True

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
        serve.add_serve_subparser(parser.add_subparsers(dest="command"))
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
        serve.add_serve_subparser(parser.add_subparsers(dest="command"))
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
        monkeypatch.setattr(serve, "_is_pid_alive", lambda _pid: True)
        assert serve.serve_status_cli() == 0
        assert "WARNING" in capsys.readouterr().out
