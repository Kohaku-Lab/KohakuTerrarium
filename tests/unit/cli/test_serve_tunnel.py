"""``kt serve tunnel`` against a running server, with an entrance on loopback."""

import argparse
import builtins
import socket
import sys
import threading
import time

import httpx
import pytest
import uvicorn

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.remote_access.control import ControlMiddleware
from kohakuterrarium.api.remote_access.manager import RemoteAccess
from kohakuterrarium.api.remote_access.ways.home import HomeWay
from kohakuterrarium.cli import serve_tunnel
from kohakuterrarium.cli.serve_tunnel import add_tunnel_subparser, serve_tunnel_cli


@pytest.fixture
def served(tmp_path, monkeypatch):
    """A server that wants a login, and the switch behind it."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(serve_tunnel, "_POLL_SECONDS", 0.05)
    app = create_app()
    app.state.auth_config = AuthConfig(multi_user="required", host_token="h")
    way = HomeWay(tmp_path / "remote-access", lambda: "127.0.0.1")
    remote = app.state.remote_access = RemoteAccess(app, ways=[way])
    sock = socket.create_server(("127.0.0.1", 0))
    config = uvicorn.Config(
        ControlMiddleware(app, remote), log_level="warning", lifespan="on"
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, args=([sock],), daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{sock.getsockname()[1]}", remote
    server.should_exit = True
    thread.join(20)
    assert not thread.is_alive() and not remote.is_open


def _run(url, *argv) -> int:
    parser = argparse.ArgumentParser()
    add_tunnel_subparser(parser.add_subparsers())
    return serve_tunnel_cli(parser.parse_args(["tunnel", *argv]), url)


def _phone(printed: list[str], numbers: list[str]) -> None:
    """Scan the printed link and wait to be allowed."""
    until = time.monotonic() + 20
    while not (links := [t for t in printed if "#pair=" in t]):
        assert time.monotonic() < until
        time.sleep(0.02)
    address, _, code = links[0].rpartition(" ")[2].partition("/#pair=")
    with httpx.Client(base_url=address, trust_env=False) as phone:
        started = phone.post("/pair/start", json={"code": code}).json()
        numbers.append(started["number"])


@pytest.mark.parametrize("answer, paired", [("y", True), ("", False)])
def test_open_ask_about_the_phone_and_close(served, monkeypatch, answer, paired):
    url, remote = served
    printed, numbers = [], []
    monkeypatch.setattr(
        builtins, "print", lambda *a, **k: printed.append(" ".join(map(str, a)))
    )
    monkeypatch.setattr(serve_tunnel, "print_qr", printed.append)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    asked = []
    monkeypatch.setattr(builtins, "input", lambda text: asked.append(text) or answer)
    phone = threading.Thread(target=_phone, args=(printed, numbers))
    phone.start()
    assert _run(url) == (0 if paired else 1)
    phone.join(20)
    assert len(asked) == 1 and any(numbers[0] in line for line in printed)
    request = remote.desk.look(remote.desk.request.ticket)
    assert request.answer == ("allowed" if paired else "refused")

    device, _ = remote.devices.add("iPad, Safari", "home")
    printed.clear()
    assert _run(url, "status") == 0
    assert "iPad, Safari" in "\n".join(printed) and device.id in "\n".join(printed)
    assert _run(url, "remove", device.id) == 0 and remote.devices.all() == []
    assert _run(url, "remove", device.id) == 1
    assert _run(url, "close") == 0 and not remote.is_open


def test_it_says_what_is_wrong(served, tmp_path, monkeypatch, capsys):
    url, _ = served
    assert _run("http://127.0.0.1:9", "status") == 1
    assert "kt serve start" in capsys.readouterr().out
    # Another config folder has another key: the server is not ours to manage.
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "other"))
    assert _run(url, "status") == 1
    assert "--home-dir" in capsys.readouterr().out
