"""``kt-aio``: a server and its worker as one service."""

import signal
import socket
import subprocess
import sys

import pytest

from kohakuterrarium.cli import _aio_entrypoint as aio


@pytest.mark.parametrize(
    ("in_file", "in_environment", "used"),
    [
        ("filetoken\n", "envtoken", "filetoken"),
        ("", "envtoken", "envtoken"),
        (" \n\t", None, None),
        (None, "envtoken", "envtoken"),
        (None, None, None),
    ],
)
def test_both_get_one_token_that_is_on_no_command_line(
    tmp_path, monkeypatch, in_file, in_environment, used
):
    started = []

    def spawn(command, env):
        started.append((command, env))
        return subprocess.Popen([sys.executable, "-c", ""])

    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
    # Set first: the run writes to them and the fixture takes that back.
    monkeypatch.setenv("KT_HOST_TOKEN", in_environment or "")
    monkeypatch.setenv("KT_HOST_TOKEN_FILE", str(tmp_path / "token"))
    if in_file is not None:
        (tmp_path / "token").write_text(in_file, encoding="utf-8")
    monkeypatch.setattr(aio, "_spawn", spawn)
    monkeypatch.setattr(aio, "_wait_for_port", lambda *_: True)
    monkeypatch.setattr(signal, "signal", lambda *_: None)
    assert aio.run() == 0

    [token] = {env["KT_HOST_TOKEN"] for _command, env in started}
    assert token == used if used else len(token) == 48
    kept = (tmp_path / "home" / "host-token").read_text(encoding="utf-8")
    assert kept == f"{token}\n"
    assert [command[1] for command, _env in started] == ["serve", "lab-client"]
    assert not any(token in command for command, _env in started)


def test_the_worker_waits_until_the_server_listens(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(aio.time, "monotonic", lambda: clock[0])
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))

        def refuse(address, timeout):
            raise ConnectionRefusedError

        def wait(seconds):
            clock[0] += seconds
            if clock[0] > 3:
                monkeypatch.setattr(socket, "create_connection", connect)

        connect = socket.create_connection
        monkeypatch.setattr(aio.time, "sleep", wait)
        monkeypatch.setattr(socket, "create_connection", refuse)
        port = server.getsockname()[1]
        assert aio._wait_for_port("127.0.0.1", port, timeout_s=2) is False
        server.listen(1)
        assert aio._wait_for_port("127.0.0.1", port, timeout_s=30) is True
