"""Integration suite for ``api/auth/program_pass``.

One workflow: the server of the desktop app, a real process, and another program of the
same user that joins it with the key file, as the VS Code extension does. The signature is
written out here once more, so that both sides cannot change it together.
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

import httpx
import pytest
import websockets

from kohakuterrarium.cli.entry import beside
from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.hosting.desktop_launch import LAUNCH_ENV
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terminal.ktui.remote.servers import running_everywhere
from kohakuterrarium.terminal.ktui.remote.session import RemoteSession
from kohakuterrarium.utils.config_dir import server_run_dir
from kohakuterrarium.utils.file.lock import FileLock
from kohakuterrarium.utils.network import host_api
from tests.helpers.network.local_http import LocalHTTPServer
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


async def _hear(port, given):
    """Whether a WebSocket of the app opens."""
    try:
        async with websockets.connect(
            f"ws://127.0.0.1:{port}/ws/runtime/graph",
            additional_headers={"X-KT-Program-Pass": given},
            proxy=None,
        ):
            return True
    except websockets.InvalidStatus:
        return False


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


class TestAppJoinedIntegration:
    def test_a_program_of_this_user_joins_the_app(self, tmp_path, monkeypatch):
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
            assert answer.status_code == 403
            assert asyncio.run(_hear(port, given))
            assert not asyncio.run(_hear(port, ""))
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
            assert app.http.post("/api/desktop/page").status_code == 401
            # The pass is not the way of the window, which still comes in once.
            assert app.http.get("/?kt_launch=launch").status_code == 302
        finally:
            app.end()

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
                one.wait(20)
                one.stdout.close()
            if app is not None:
                app.end()
