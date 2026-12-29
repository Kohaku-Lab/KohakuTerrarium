"""Integration suite for ``api/auth/gates``: who comes into the server of the desktop app.

It is a real process. Another program of the same user joins it with the key file, as the VS
Code extension does; the signature is written out here once more, so that both sides cannot
change it together. An agent of another computer comes in with an invitation, and the page
once the user allows it, both through a proxy of the user.
"""

import asyncio
import hashlib
import hmac
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from argparse import Namespace
from http.server import BaseHTTPRequestHandler
from types import SimpleNamespace

import httpx
import pytest
import websockets

from kohakuterrarium.cli.entry import beside
from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.hosting.desktop_launch import LAUNCH_ENV, home_url
from kohakuterrarium.serving.desktop.links import AppLinks
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terminal.ktui.remote.servers import running_everywhere
from kohakuterrarium.terminal.ktui.remote.session import RemoteSession
from kohakuterrarium.utils.config_dir import server_run_dir
from kohakuterrarium.utils.file.lock import FileLock
from kohakuterrarium.utils.network import host_api
from tests.helpers.managers.outside_agent import Machine, kt_link
from tests.helpers.network.local_http import LocalHTTPServer
from tests.helpers.network.own_address import OwnAddress
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(240)

CREATURE = "name: worker\nsystem_prompt: You work.\ninput: {type: none}\noutput: {type: none}\n"


# The server of the app over a page of its own, for a checkout may have none built.
SERVER = """
import sys
from pathlib import Path
from kohakuterrarium.serving.desktop import server

server.WEB_DIST_DIR = Path(sys.argv.pop(1))
sys.exit(server.main())
"""


def _signed(key, port, at=None):
    at = int(time.time()) if at is None else at
    nonce = secrets.token_urlsafe(18)
    text = f"kt-join {port} {at} {nonce}"
    digest = hmac.new(key.encode(), text.encode(), hashlib.sha256).hexdigest()
    return {"X-KT-Join": f"{at}.{nonce}.{digest}"}


class _App:
    """The server of the desktop app, with the log it writes."""

    def __init__(self, folder):
        self._state = folder / "app.json"
        self._state.unlink(missing_ok=True)
        self._log = (folder / "app.log").open("w", encoding="utf-8")
        page = folder / "page"
        page.mkdir(exist_ok=True)
        (page / "index.html").write_text(
            "<!doctype html><html><title>KT</title></html>"
        )
        self._process = subprocess.Popen(
            [
                *(sys.executable, "-c", SERVER, str(page)),
                *("--source", "--port", "0", "--state-path", str(self._state)),
            ],
            env={**os.environ, LAUNCH_ENV: "launch"},
            stdout=self._log,
            stderr=self._log,
        )
        end = time.monotonic() + 120
        while not self._state.exists():
            assert self._process.poll() is None and time.monotonic() < end
            time.sleep(0.05)
        self.port = json.loads(self._state.read_text(encoding="utf-8"))["port"]
        self.http = httpx.Client(
            base_url=f"http://127.0.0.1:{self.port}", trust_env=False, timeout=60
        )

    def join(self, headers):
        return self.http.post("/api/desktop/join", headers=headers)

    def status(self, given, path="/api/auth/capabilities"):
        return self.http.get(path, headers={"X-KT-Program-Pass": given}).status_code

    def end(self):
        self.http.close()
        if self._process.poll() is None:
            self._state.write_text('{"status": "shutdown"}', encoding="utf-8")
            self._process.wait(60)
        self._log.close()


# What a second ``kt web`` does before it starts a server; ``looks`` comes first.
SECOND = """
from argparse import Namespace
from kohakuterrarium.cli.entry import beside

beside.has_browser = lambda: False
print("looks", flush=True)
found = beside.opened_running(Namespace(port=None, host=None, dev=False))
print("found" if found else "starts one", flush=True)
"""


class _Page(BaseHTTPRequestHandler):
    def log_message(self, *_said):
        pass

    def do_GET(self):
        self.send_response(200 if self.path == "/" else 404)
        self.send_header("Content-Type", "text/html")
        self.end_headers()


class _SlowStart:
    """The clock of a start that waits for another one, which announces its port after
    half a minute and answers there a moment later."""

    def __init__(self):
        self._now = 0.0
        self.server = LocalHTTPServer(("127.0.0.1", 0), _Page, bind_and_activate=False)
        self.server.server_bind()

    def monotonic(self):
        return self._now

    def sleep(self, seconds):
        before, self._now = self._now, self._now + seconds
        if before < 30 <= self._now:
            host_api.announce(self.server.server_port)
        elif before < 31 <= self._now:
            self.server.server_activate()
            threading.Thread(target=self.server.serve_forever, daemon=True).start()


async def _hears(url, headers):
    """True when a WebSocket of the app opens, else the status it is refused with."""
    try:
        async with websockets.connect(
            f"{url.replace('http', 'ws')}/ws/runtime/graph",
            additional_headers=headers,
            proxy=None,
        ):
            return True
    except websockets.InvalidStatus as refused:
        return refused.response.status_code


async def _open_until(url, headers, act):
    """What ``act`` gives, which has to end a WebSocket that is open at ``url``."""
    async with websockets.connect(
        f"{url.replace('http', 'ws')}/ws/changes",
        additional_headers=headers,
        proxy=None,
    ) as socket:
        done = await asyncio.to_thread(act)
        with pytest.raises(websockets.ConnectionClosed):
            while True:
                await asyncio.wait_for(socket.recv(), 20)
        return done


async def _shown_in_ktui():
    """The running sessions a terminal finds that open there, each with the port of its KT."""
    opened = {}
    for one in await running_everywhere():
        session = RemoteSession(one["url"], one["session_id"])
        await session.open()
        link = asyncio.create_task(session.run())
        try:
            await wait_until(lambda: session.connected, what="the socket", timeout=20)
            opened[one["session_id"]] = httpx.URL(one["url"]).port
        finally:
            link.cancel()
            await session.close()
    return opened


def _home(tmp_path, monkeypatch):
    """The config folder of a KT whose model says "fine", with a creature to start."""
    config = tmp_path / "kt"
    monkeypatch.setenv("KT_CONFIG_DIR", str(config))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    monkeypatch.setenv("KT_SECRET_STORE", "file")
    script = tmp_path / "script.json"
    script.write_text(json.dumps({"script": ["fine"]}), encoding="utf-8")
    monkeypatch.setenv("KT_TEST_LLM_SCRIPT", str(script))
    monkeypatch.chdir(tmp_path)
    (tmp_path / "worker").mkdir()
    (tmp_path / "worker" / "config.yaml").write_text(CREATURE, encoding="utf-8")
    return config


class TestAppJoinedIntegration:
    def test_a_program_of_this_user_joins_the_app(self, tmp_path, monkeypatch):
        config = _home(tmp_path, monkeypatch)

        app = _App(tmp_path)
        try:
            port = app.port
            # It wrote down where it serves, and left the key for this user.
            announced = [p.name for p in (config / "runtime" / "host-api").iterdir()]
            assert any(name.endswith(f"-{port}") for name in announced)
            key = (config / "remote-access" / "control.key").read_text("ascii").strip()

            now = int(time.time())
            signed = _signed(key, port)
            refused = [
                {},
                _signed("k" * 43, port),
                _signed(key, port + 1),
                _signed(key, port, now - 120),
                _signed(key, port, now + 120),
                {**signed, "Host": f"192.168.1.5:{port}"},
                {**signed, "Origin": "https://example.com"},
                {**signed, "X-Forwarded-For": "203.0.113.7"},
            ]
            assert {app.join(one).status_code for one in refused} <= {401, 403}
            assert app.status("") == 401

            joined = app.join(signed)
            assert joined.status_code == 200
            given = joined.json()["pass"]
            assert app.join(signed).status_code == 401

            assert app.status(given) == 200
            assert app.status(given[:-1]) == 401
            elsewhere = {"X-KT-Program-Pass": given, "Host": "192.168.1.5"}
            answer = app.http.get("/api/auth/capabilities", headers=elsewhere)
            assert answer.status_code in (401, 403)
            here = f"http://127.0.0.1:{port}"
            assert asyncio.run(_hears(here, {"X-KT-Program-Pass": given})) is True
            # By this number the extension knows that it has to join again.
            assert asyncio.run(_hears(here, {})) == 403
            # What it starts there is the app's: another KT is told who has the session.
            started = app.http.post(
                "/api/sessions/active/agents",
                json={"config_path": str(tmp_path / "worker"), "pwd": str(tmp_path)},
                headers={"X-KT-Program-Pass": given},
            )
            assert started.status_code == 200, started.text
            # A terminal finds the app without being told and shows the session.
            assert asyncio.run(_shown_in_ktui()) == {started.json()["session_id"]: port}
            (lock,) = (tmp_path / "sessions").glob("*.lock")
            with pytest.raises(SessionLockedError, match="the KohakuTerrarium app"):
                SessionStore(lock.with_suffix(""), writer_lock=True)
            # `kt web` opens its page in the browser, by an address that works once.
            pages = []
            monkeypatch.setattr(webbrowser, "open", lambda url: pages.append(url) or 1)
            monkeypatch.setattr(beside, "has_browser", lambda: True)
            assert beside.opened_running(Namespace(port=None, host=None, dev=False))
            with httpx.Client(trust_env=False, follow_redirects=True) as browser:
                assert "<html" in browser.get(pages[0]).text
                assert browser.get(app.http.base_url.join("/api/sessions")).is_success
            assert app.http.get(pages[0]).status_code == 401
            # So does a window of `kt app` whose own KT ended and that finds this one there.
            links = AppLinks(SimpleNamespace(load_url=pages.append))
            assert not links.open_page_again()
            links.set_home(home_url(port))
            assert links.open_page_again()
            with httpx.Client(trust_env=False, follow_redirects=True) as stale:
                assert "<html" in stale.get(pages[-1]).text
            assert app.http.post("/api/desktop/page").status_code == 401
            # The pass is not the way of the window, which still comes in once.
            assert app.http.get("/?kt_launch=launch").status_code == 302
        finally:
            app.end()
        assert not links.open_page_again()

        # The next start knows neither the pass nor a login that was not given.
        (config / "config.toml").write_text(
            '[auth]\nhost_token = "secret"\nloopback_bypass = false\n',
            encoding="utf-8",
        )
        app = _App(tmp_path)
        try:
            assert app.status(given) == 401
            given = app.join(_signed(key, app.port)).json()["pass"]
            assert app.status(given, "/api/sessions") == 401
            opened = app.http.get(
                "/api/settings/ui-prefs",
                headers={"X-KT-Program-Pass": given, "X-KT-Host-Token": "secret"},
            )
            assert opened.status_code == 200
        finally:
            app.end()

    def test_another_computer_comes_through_the_users_own_address(
        self, tmp_path, monkeypatch
    ):
        """Fault: behind Tailscale Serve every call of ``kt-link`` was refused, and so was
        the page, with words that named no way in."""
        _home(tmp_path, monkeypatch)
        app = _App(tmp_path)
        window = app.http
        name = "my-pc.example.ts.net"
        try:
            with (
                OwnAddress(app.port, name) as own,
                httpx.Client(base_url=own.url, trust_env=False, timeout=60) as outside,
            ):
                assert window.get("/?kt_launch=launch").status_code == 302

                def ask(path, body):
                    answer = window.post(f"/api/sessions/{path}", json=body)
                    assert answer.status_code == 200, answer.text
                    return answer.json()

                folder = {"config_path": str(tmp_path / "worker"), "pwd": str(tmp_path)}
                session = ask("active/agents", folder)["session_id"]
                ask(f"topology/{session}/channels", {"name": "plans"})
                guests = f"{session}/guests/invitations"

                # The agent joins, says something in the channel and hears the user there.
                agent = Machine(tmp_path / "agent")
                text = ask(guests, {"at": own.url})["text"]
                (line,) = [one for one in text.splitlines() if "kt-link join" in one]
                assert "You are claude" in kt_link(
                    agent, *line.split()[1:], "--name", "claude"
                )
                kt_link(agent, "send", "#plans", "from afar")
                said = {"content": "who tests it?", "sender": "human"}
                ask(f"topology/{session}/channels/plans/send", said)
                assert "who tests it?" in kt_link(agent, "wait", "--for", "30")
                assert "#plans claude" in kt_link(agent, "read", "#plans")
                program = outside.get("/api/link/kt-link.py")
                assert program.status_code == 200 and "kt-link" in program.text

                # The address of the window leads nowhere from afar; the text says so.
                at_home = f"http://127.0.0.1:{app.port}"
                text = ask(guests, {"at": at_home})["text"]
                assert f"in place of {at_home}" in text

                # Without a key or a code it gets nothing but what to do.
                refused = [
                    outside.post("/api/link/call", json={"verb": "who"}),
                    outside.post(
                        "/api/link/call",
                        json={"verb": "who"},
                        headers={"X-KT-Link-Key": "f" * 64},
                    ),
                    outside.post("/api/link/join", json={"code": "abcd-efgh"}),
                ]
                assert [one.status_code for one in refused] == [403] * 3
                assert all(
                    "invitation" in one.json()["detail"]["message"] for one in refused
                )

                # The page is refused with the way in, which is offered in the window.
                page = {"Accept": "text/html", "Origin": f"https://{name}"}
                socket = {"Origin": f"https://{name}"}
                api = "/api/settings/ui-prefs"
                shown = outside.get("/", headers=page)
                assert shown.status_code == 403 and name in shown.text
                assert "Settings > Phone and remote" in shown.text
                assert outside.get(api).status_code == 403
                assert asyncio.run(_hears(own.url, socket)) == 403
                public = window.get("/api/remote-access").json()["public"]
                assert public["refused"]["name"] == name

                def allow(yes, name=name):
                    pressed = {"json": {"allow": yes, "name": name}}
                    answer = window.post("/api/remote-access/public", **pressed)
                    assert answer.status_code == 200, answer.text
                    return answer.json()["public"]

                def website_gets_nothing():
                    """A site that gives a name of its own the address 127.0.0.1."""
                    site = f"evil.example:{app.port}"
                    asks = {"Host": site, "X-Forwarded-Host": name}
                    asks["Origin"] = f"http://{site}"
                    answer = httpx.get(f"{at_home}{api}", headers=asks, trust_env=False)
                    assert answer.status_code == 403 and "port" in answer.text
                    assert asyncio.run(_hears(at_home, asks)) == 403

                website_gets_nothing()
                public = window.get("/api/remote-access").json()["public"]
                assert public["refused"]["address"] == f"https://{name}"
                assert allow(True)["names"] == [name]
                website_gets_nothing()
                assert "<html" in outside.get("/", headers=page).text
                assert outside.get(api, headers=socket).status_code == 200
                assert asyncio.run(_hears(own.url, socket)) is True
                assert name in window.get("/api/audit").text
                # Another name of the same proxy is offered by itself.
                with OwnAddress(app.port, "kt.example.com") as other_name:
                    answer = httpx.get(f"{other_name.url}{api}", trust_env=False)
                    assert answer.status_code == 403
                public = window.get("/api/remote-access").json()["public"]
                assert public["refused"]["name"] == "kt.example.com"

                # At the computer itself nobody comes in without the window's cookie, and
                # it does not count for the page of another program there.
                cookie = "; ".join(f"{k}={v}" for k, v in window.cookies.items())
                other = {"Cookie": cookie, "Origin": "http://127.0.0.1:9999"}
                with httpx.Client(base_url=at_home, trust_env=False) as stranger:
                    for headers in ({}, {"Origin": f"https://{name}"}, other):
                        answer = stranger.get(api, headers=headers)
                        assert answer.status_code == 401
                        assert "kt web" in answer.text
                        assert asyncio.run(_hears(at_home, headers)) == 403
                    own_page = {"Cookie": cookie, "Origin": at_home}
                    assert stranger.get(api, headers=own_page).status_code == 200

                # Taken away, it loses what it has open too.
                taken = asyncio.run(_open_until(own.url, socket, lambda: allow(False)))
                assert taken["names"] == []
                assert outside.get(api).status_code == 403
                assert "#plans" in kt_link(agent, "who")
        finally:
            app.end()

    def test_two_at_once_are_one_kt(self, tmp_path, monkeypatch):
        """Fault: two ``kt web`` at the same moment were two servers for one user."""
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "kt"))
        monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
        monkeypatch.setenv("KT_SECRET_STORE", "file")
        monkeypatch.setenv("LC_ALL", "C.UTF-8")
        # The first one takes long: its port is known before anything answers there.
        slow = _SlowStart()
        with monkeypatch.context() as waiting:
            waiting.setattr(beside, "time", slow)
            waiting.setattr(beside, "has_browser", lambda: False)
            with FileLock(server_run_dir() / "web.lock"):
                assert beside.opened_running(Namespace(port=None, host=None, dev=False))
        host_api.withdraw(slow.server.server_port)
        slow.server.shutdown()
        slow.server.server_close()

        first = "import time\n" + SECOND + "time.sleep(600)\n"
        started = []
        app = None
        try:
            for code in (first, SECOND):
                one = subprocess.Popen(
                    [sys.executable, "-c", code], stdout=subprocess.PIPE, text=True
                )
                started.append(one)
                assert one.stdout.readline().strip() == "looks"
                if code is first:
                    assert one.stdout.readline().strip() == "starts one"
            # The server that the first one starts.
            app = _App(tmp_path)
            said, _ = started[1].communicate(timeout=60)
            assert f"http://127.0.0.1:{app.port}" in said
            assert said.splitlines()[-1] == "found"
        finally:
            for one in started:
                one.kill()
                one.wait(30)
                one.stdout.close()
            if app is not None:
                app.end()
