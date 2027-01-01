"""Integration suite for how a server ends: its start, its open connections, its sessions.

One workflow, for each way to start a server without ``kt serve``: a creature is in a
turn, the browser that watches it is cut off, another caller still waits for its answer,
and the server is asked to end. The server is a real process with a scripted model.
"""

import asyncio
import json
import os
import socket
import struct
import subprocess
import sys
import threading
from contextlib import suppress
from pathlib import Path

import httpx
import pytest
from websockets.sync.client import connect

from kohakuterrarium.api.remote_access.entrance.listener import Listener
from kohakuterrarium.serving.desktop.stay.record import new_record, read_record
from kohakuterrarium.hosting.ending import END_SECONDS, REQUESTS_SECONDS
from kohakuterrarium.session.run_state import STOP_SHUTDOWN, stop_reason
from kohakuterrarium.session.readonly.reader import SessionReader
from kohakuterrarium.session.store.events.append import HOOK_TIMING
from tests.helpers.network.ports import free_port
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

CREATURE = """\
name: worker
system_prompt: You work.
input: {type: none}
output: {type: none}
"""
# Far longer than a server may take to end.
LONG = {"response": "one more step. " * 2000, "delay_per_chunk": 0.05, "chunk_size": 5}
# The open requests, the sessions, and a slow computer.
MAY_TAKE = REQUESTS_SECONDS + END_SECONDS


# Ctrl+C for a process without a console: it presses it itself once a file is there.
API_MAIN = """
import os, runpy, signal, sys, threading, time

def press():
    while not os.path.exists("ctrl-c"):
        time.sleep(0.05)
    signal.raise_signal(signal.SIGINT)

threading.Thread(target=press, daemon=True).start()
sys.argv = ["main", "--host", "127.0.0.1", "--port", sys.argv[1]]
runpy.run_module("kohakuterrarium.api.main", run_name="__main__")
"""


# The Java service of the app, when it is opened again while its host ends.
PHONE_TWICE = """
import os
from pathlib import Path
from kohakuterrarium.serving import android

for _ in range(2):
    for name in ("port.txt", "shutdown"):
        Path(os.environ["KT_CONFIG_DIR"], name).unlink(missing_ok=True)
    android.main()
"""


class _ApiMain:
    """``python -m kohakuterrarium.api.main``, ended with Ctrl+C."""

    def __init__(self, log) -> None:
        self.port = free_port()
        command = [sys.executable, "-c", API_MAIN, str(self.port)]
        self.process = subprocess.Popen(command, stdout=log, stderr=log)

    def end(self) -> None:
        Path("ctrl-c").touch()


class _AppServer:
    """The server of the desktop app, ended by its window."""

    def __init__(self, log) -> None:
        self._record = new_record()
        command = [sys.executable, "-m", "kohakuterrarium.serving.desktop.server"]
        command += ["--source", "--port", "0", "--state-path", str(self._record)]
        command += ["--parent-pid", str(os.getpid())]
        self.process = subprocess.Popen(command, stdout=log, stderr=log)

    @property
    def port(self) -> int:
        """The port it found free; 0 until it has one."""
        return read_record(self._record).get("port", 0)

    def end(self) -> None:
        self._record.write_text(json.dumps({"status": "shutdown"}), encoding="utf-8")


class _PhoneHost:
    """The server inside the Android app, ended by the marker of its Java service."""

    code = ("-m", "kohakuterrarium.serving.android")

    def __init__(self, log) -> None:
        self._folder = Path(os.environ["KT_CONFIG_DIR"])
        self._port_file = self._folder / "port.txt"
        told = {
            "KT_PORT_FILE": str(self._port_file),
            "KT_SERVE_PORT": str(free_port()),
        }
        command = [sys.executable, *self.code]
        self.process = subprocess.Popen(
            command, stdout=log, stderr=log, env={**os.environ, **told}
        )

    @property
    def port(self) -> int:
        """The port it told the app; 0 until it has."""
        return int(self._port_file.read_text()) if self._port_file.exists() else 0

    def end(self) -> None:
        (self._folder / "shutdown").touch()


class _PhoneOpenedAgain(_PhoneHost):
    """The same app, whose process serves a second time after the first end."""

    code = ("-c", PHONE_TWICE)


def _answers(server) -> bool:
    """Whether the server takes requests; it fails at once for one that has ended."""
    assert server.process.poll() is None
    if not server.port:
        return False
    try:
        address = f"http://127.0.0.1:{server.port}/healthz"
        return httpx.get(address, trust_env=False).status_code == 200
    except httpx.TransportError:
        return False


def _hears_it_work(page) -> str:
    """What a page is told until the creature is well into its turn."""
    said = ""
    while said.count("step") < 3:
        frame = json.loads(page.recv(timeout=60))
        said += frame["content"] if frame["type"] == "text" else ""
    return said


def _cut_off(browser) -> None:
    """Break a connection as a killed browser does: with a reset, not a goodbye."""
    browser.socket.setsockopt(
        socket.SOL_SOCKET,
        socket.SO_LINGER,
        struct.pack("hh" if os.name == "nt" else "ii", 1, 0),
    )
    browser.socket.close()


@pytest.fixture
def sessions(tmp_path, monkeypatch) -> Path:
    """The session folder of a KT with one creature and a scripted model."""
    sessions = tmp_path / "sessions"
    script = tmp_path / "script.json"
    script.write_text(json.dumps({"script": [LONG, LONG]}), encoding="utf-8")
    for name, value in {
        "KT_CONFIG_DIR": tmp_path / "kt",
        "KT_SESSION_DIR": sessions,
        "KT_SECRET_STORE": "file",
        "KT_TEST_LLM_SCRIPT": script,
    }.items():
        monkeypatch.setenv(name, str(value))
    monkeypatch.chdir(tmp_path)
    (tmp_path / "worker").mkdir()
    (tmp_path / "worker" / "config.yaml").write_text(CREATURE, encoding="utf-8")
    return sessions


@pytest.mark.parametrize("start", [_ApiMain, _AppServer, _PhoneHost])
def test_a_server_ends_in_time_and_keeps_the_turn_that_ran(tmp_path, sessions, start):
    log_path = tmp_path / "server.log"
    with log_path.open("w", encoding="utf-8") as log:
        server = start(log)
        try:
            wait_until_sync(lambda: _answers(server))
            site = f"127.0.0.1:{server.port}"
            client = httpx.Client(
                base_url=f"http://{site}/api/sessions", trust_env=False, timeout=120
            )

            def begin():
                body = {"config_path": str(tmp_path / "worker"), "pwd": str(tmp_path)}
                made = client.post("/active/agents", json=body).json()
                return f"/{made['session_id']}/creatures/{made['agent_id']}/chat"

            told = []

            def ask(chat):
                with suppress(httpx.HTTPError):
                    told.append(client.post(chat, json={"message": "work"}).status_code)

            watched, asked = begin(), begin()
            pages = f"ws://{site}/ws/sessions"
            with connect(pages + watched) as browser, connect(pages + asked) as page:
                browser.send(json.dumps({"type": "input", "content": "work"}))
                asking = threading.Thread(target=ask, args=(asked,), daemon=True)
                asking.start()
                heard = [_hears_it_work(browser), _hears_it_work(page)]
                _cut_off(browser)
                server.end()
                server.process.wait(MAY_TAKE)
            assert server.process.returncode == 0
            asking.join(30)
            # Whoever still waits is told to come back, not that something broke.
            assert told == [503]
        finally:
            if server.process.poll() is None:
                server.process.kill()
            server.process.wait()

    saved = sorted(sessions.glob("*.kohakutr"))
    assert len(saved) == 2
    for path in saved:
        with SessionReader(path) as reader:
            # It was open when the server ended, so the next start opens it again.
            assert stop_reason(reader.meta["lifecycle"]) == STOP_SHUTDOWN
            events = reader.events()
        # The timings of the hooks that a stop runs come after the turn.
        kinds = [event["type"] for event in events if event["type"] != HOOK_TIMING]
        assert kinds[-1] == "processing_end"
        assert "activity:interrupt" in kinds
        said = "".join(e["content"] for e in events if e["type"] == "text_chunk")
        assert any(said.startswith(part) for part in heard)


async def test_a_connection_that_rests_is_kept_for_the_next_request(monkeypatch):
    """A proxy before KT uses a connection again after up to two minutes; the end of the
    server waits for none that rests."""

    async def app(scope, receive, send):
        length = [(b"content-length", b"2")]
        await send({"type": "http.response.start", "status": 200, "headers": length})
        await send({"type": "http.response.body", "body": b"ok"})

    loop, rested = asyncio.get_running_loop(), 0.0
    clock = loop.time
    monkeypatch.setattr(loop, "time", lambda: clock() + rested)
    server = Listener(app, "127.0.0.1", 0)
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.port)
    try:
        for _ in range(3):
            writer.write(b"GET / HTTP/1.1\r\nHost: kt\r\n\r\n")
            answer = await reader.readuntil(b"ok")
            assert answer.startswith(b"HTTP/1.1 200")
            rested += 121.0
            # What is due by now is done before the next request.
            await asyncio.sleep(0.01)
        began = loop.time()
        await server.stop()
        assert loop.time() - began < 1.5
        assert await reader.read() == b""
    finally:
        writer.close()
        await server.stop()


def test_the_phone_app_opened_again_at_once_has_its_session_open(tmp_path, sessions):
    with (tmp_path / "server.log").open("w", encoding="utf-8") as log:
        server = _PhoneOpenedAgain(log)
        try:
            wait_until_sync(lambda: _answers(server))
            site = f"http://127.0.0.1:{server.port}/api/sessions/active"
            body = {"config_path": str(tmp_path / "worker"), "pwd": str(tmp_path)}
            with httpx.Client(trust_env=False, timeout=60) as client:
                made = client.post(f"{site}/agents", json=body).json()
                server.end()
                marker = tmp_path / "kt" / "shutdown"
                wait_until_sync(lambda: not marker.exists() and _answers(server))

                def opened():
                    found = client.get(site).json()
                    return [session["session_id"] for session in found]

                wait_until_sync(lambda: opened() == [made["session_id"]])
                server.end()
                server.process.wait(MAY_TAKE)
            assert server.process.returncode == 0
        finally:
            if server.process.poll() is None:
                server.process.kill()
            server.process.wait()
