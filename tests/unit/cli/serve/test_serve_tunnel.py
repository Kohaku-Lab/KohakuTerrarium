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
from kohakuterrarium.api.remote_access.ways import tunneled
from kohakuterrarium.api.remote_access.ways.cloudflare.fixed import CloudflareFixedWay
from kohakuterrarium.api.remote_access.ways.cloudflare.quick import CloudflareQuickWay
from kohakuterrarium.api.remote_access.ways.download import ProgramDownload
from kohakuterrarium.api.remote_access.ways.home import HomeWay
from kohakuterrarium.api.remote_access.ways.ngrok import NgrokWay
from kohakuterrarium.cli.parser.server import add_tunnel_subparser
from kohakuterrarium.cli.serve import tunnel as serve_tunnel
from kohakuterrarium.cli.serve.tunnel import serve_tunnel_cli
from kohakuterrarium.hosting.records import write_json
from kohakuterrarium.hosting.tunnel.cloudflared.program import ProgramError
from kohakuterrarium.mcp_server.endpoint import EndpointStore

from tests.helpers.network.fake_tunnel_programs import about, launcher
from tests.helpers.waiting import wait_until_sync


@pytest.fixture
def served(tmp_path, monkeypatch):
    """A server that wants a login, and the switch behind it."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(serve_tunnel, "_POLL_SECONDS", 0.05)
    app = create_app()
    app.state.auth_config = AuthConfig(multi_user="required", host_token="h")
    way = HomeWay(tmp_path / "remote-access", lambda: "127.0.0.1")
    remote = app.state.remote_access
    remote._ways = {way.id: way}
    sock = socket.create_server(("127.0.0.1", 0))
    config = uvicorn.Config(app, log_level="warning", lifespan="on")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, args=([sock],), daemon=True)
    thread.start()
    wait_until_sync(lambda: server.started, what="the server")
    yield f"http://127.0.0.1:{sock.getsockname()[1]}", remote
    server.should_exit = True
    thread.join(30)
    assert not thread.is_alive() and not remote.is_open


class _Program:
    """A program that is not there until it is downloaded."""

    available = True
    size = 56_000_000

    def __init__(self, fails):
        self.present = self.asked = False
        self._fails = fails

    def path(self):
        return self.place

    def download(self, progress):
        self.asked = True
        if self._fails:
            raise ProgramError(self._fails)
        progress(self.size, self.size)
        self.present = True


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
    phone.join(30)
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


@pytest.mark.parametrize(
    "terminal, fails, said",
    [
        (True, "fingerprint_wrong", "not the published one"),
        (True, None, "the tunnel gave no address"),
        (False, None, "the tunnel gave no address"),
    ],
)
def test_the_program_of_a_way_is_named_and_downloaded(
    served, monkeypatch, capsys, terminal, fails, said
):
    url, remote = served
    program = _Program(fails)
    way = CloudflareQuickWay(remote.folder, ProgramDownload(program))
    (remote.folder / "fake").mkdir(parents=True, exist_ok=True)
    (remote.folder / "fake" / "refuse").touch()
    program.place = launcher(remote.folder / "fake", "cloudflared")
    way.download.on_change = remote._note_change
    remote._ways[way.id] = way
    monkeypatch.setattr(sys.stdin, "isatty", lambda: terminal, raising=False)
    assert _run(url, "--way", "cloudflare-quick") == 1
    shown = capsys.readouterr().out
    assert "56 MB" in shown and "cloudflare.com/website-terms" in shown
    assert ("takes up to a minute" in shown) == (fails is None)
    assert said in shown and program.asked and program.present == (fails is None)


def test_a_fixed_address_is_set_up_by_answering(served, monkeypatch, capsys):
    url, remote = served
    folder = remote.folder / "fake"
    program = _Program(None)
    program.present, program.place = True, launcher(folder, "cloudflared")
    way = CloudflareFixedWay(remote.folder, ProgramDownload(program), folder / "home")
    way.setup.on_change = remote._note_change
    remote._ways[way.id] = way
    answers = ["", "taken.example.com", "kt.example.com"]

    def answer(question):
        if "Enter" in question:
            (folder / "logged_in").touch()
        return answers.pop(0)

    monkeypatch.setattr(sys.stdin, "isatty", lambda: bool(answers), raising=False)
    monkeypatch.setattr(builtins, "input", answer)
    assert _run(url, "--way", "cloudflare-fixed") == 0
    said = capsys.readouterr().out
    assert "already uses this name" in said and "https://kt.example.com/#pair=" in said

    # The address is lost for a while: the command waits for it and opens no other.
    program_id = about(folder)["pid"]
    monkeypatch.setattr(tunneled, "_SETTLE_SECONDS", 0)
    (folder / "lost").touch()
    wait_until_sync(lambda: remote.status()["state"] == "waiting", what="the loss")
    assert _run(url, "status") == 0
    assert "is not reachable at the moment" in capsys.readouterr().out
    threading.Timer(0.3, (folder / "again").touch).start()
    assert _run(url, "--way", "cloudflare-fixed") == 0
    assert "https://kt.example.com/#pair=" in capsys.readouterr().out
    assert about(folder)["pid"] == program_id

    # The home network opens beside it, and is closed without it.
    assert _run(url) == 0
    said = capsys.readouterr().out
    assert "http://127.0.0.1:" in said and "https://kt.example.com" not in said
    assert _run(url, "status") == 0
    said = capsys.readouterr().out
    assert "http://127.0.0.1:" in said and "https://kt.example.com" in said
    assert _run(url, "close", "--way", "home") == 0
    assert "Still open: https://kt.example.com" in capsys.readouterr().out
    assert [one["way"] for one in remote.status()["openings"]] == [way.id]
    assert _run(url, "forget", "cloudflare-fixed") == 0
    assert not remote.is_open and way.setup.address() is None


def test_an_ngrok_key_is_asked_for_without_showing_it(served, monkeypatch, capsys):
    url, remote = served
    folder = remote.folder / "fake"
    found = {}
    way = NgrokWay(remote.folder, found.get)
    remote._ways[way.id] = way
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    assert _run(url, "--way", "ngrok") == 1
    assert "https://ngrok.com/download" in capsys.readouterr().out
    found["ngrok"] = str(launcher(folder, "ngrok"))
    key = "wrong" + "2abcDEF_" * 5
    monkeypatch.setattr(serve_tunnel.getpass, "getpass", lambda _: key)
    monkeypatch.setattr(builtins, "input", lambda _: "")
    assert _run(url, "--way", "ngrok") == 1
    said = capsys.readouterr().out
    assert "ERR_NGROK_105" in said and key not in said
    assert "mcp-serve" not in said

    # ``kt mcp-serve`` has the address: ngrok refuses, and the command says who has it.
    way.setup.forget()
    key = "2abcDEF_" * 5
    monkeypatch.setattr(builtins, "input", lambda _: "calm-owl.invalid")
    (folder / "refuse").touch()
    store = EndpointStore(remote.folder.parent)
    origin = "https://calm-owl.invalid"
    store.save_active("run", store.build(None, public_origin=origin))
    write_json(store.runtime_path, {"run_id": "run"})
    with store.instance_lock:
        for command in (["--way", "ngrok"], ["status"]):
            _run(url, *command)
            assert "kt mcp-serve stop" in capsys.readouterr().out
    _run(url, "status")
    assert "mcp-serve" not in capsys.readouterr().out


def test_public_requests_are_allowed_and_refused_again(served, capsys):
    url, remote = served
    remote.public._state.auth_config = AuthConfig()
    page = f"{url}/api/remote-access"
    public = {"Host": "kt.example.com"}
    assert httpx.get(page, headers=public).status_code == 403
    assert _run(url, "status") == 0
    said = capsys.readouterr().out
    assert "kt.example.com was refused" in said and "allow-public" in said
    assert _run(url, "allow-public") == 0
    assert httpx.get(page, headers=public).status_code == 200
    _run(url, "status")
    assert "without a login (allow-public)" in capsys.readouterr().out
    assert _run(url, "refuse-public") == 0
    assert httpx.get(page, headers=public).status_code == 403


def test_the_app_is_told_which_address_may_reach_it(served, capsys):
    url, remote = served
    remote.public._state.auth_config = AuthConfig()
    # A name is nothing for a server that lets in every address or none.
    assert _run(url, "allow-public", "my-pc.example.ts.net") == 1
    assert "allow-public" in capsys.readouterr().out and remote.public.refuses()

    remote.public.is_app = True
    assert _run(url, "allow-public") == 1
    assert "allow-public my-pc." in capsys.readouterr().out
    assert _run(url, "allow-public", "https://My-PC.example.ts.net/") == 0
    assert "refuse-public my-pc.example.ts.net" in capsys.readouterr().out
    assert _run(url, "allow-public", "127.0.0.1") == 1
    assert _run(url, "allow-public", "other.example.com") == 0
    assert remote.public.names == ("my-pc.example.ts.net", "other.example.com")
    assert _run(url, "refuse-public", "other.example.com") == 0
    _run(url, "status")
    said = capsys.readouterr().out
    assert "at my-pc.example.ts.net without a login" in said
    assert _run(url, "refuse-public") == 0
    assert remote.public.names == () and remote.public.refuses()


def test_it_says_what_is_wrong(served, tmp_path, monkeypatch, capsys):
    url, _ = served
    assert _run("http://127.0.0.1:9", "status") == 1
    assert "kt serve start" in capsys.readouterr().out
    # Another config folder has another key: the server is not ours to manage.
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "other"))
    assert _run(url, "status") == 1
    assert "--home-dir" in capsys.readouterr().out


@pytest.mark.parametrize("answer, allowed", [("y", True), ("", False)])
def test_the_code_for_a_page_and_the_question_about_it(
    served, monkeypatch, capsys, answer, allowed
):
    url, remote = served
    assert _run(url, "page") == 1
    assert "no page needs a code" in capsys.readouterr().out
    remote.public._state.auth_config = AuthConfig()
    site = "https://kt.example.com"
    numbers = []

    def bring_code():
        until = time.monotonic() + 20
        while (code := remote.pages.desk.code) is None:
            assert time.monotonic() < until
            time.sleep(0.02)
        steps = f"{url}/api/remote-access/pages/start"
        started = httpx.post(
            steps, json={"code": code}, headers={"Origin": site}, trust_env=False
        )
        numbers.append(started.json()["number"])

    asked = []
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(builtins, "input", lambda text: asked.append(text) or answer)
    page = threading.Thread(target=bring_code)
    page.start()
    assert _run(url, "page", "kt.example.com") == (0 if allowed else 1)
    page.join(30)
    said = capsys.readouterr().out
    assert len(asked) == 1 and numbers[0] in said and f"The website {site}" in said
    assert f"{site}/#connect=" in said and "on this computer" in said

    remote.pages.allow("Windows, Chrome", site)
    remote.pages.note_refused("https://evil.example")
    assert _run(url, "status") == 0
    said = capsys.readouterr().out
    assert f"{site}, Windows, Chrome" in said
    assert "1 requests from the website https://evil.example" in said
