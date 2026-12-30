"""E2E journey: a server becomes a machine by the SSH login of its user alone.

All ends are real ``kt`` processes with homes of their own; the seams are the model
(``KT_TEST_LLM_SCRIPT``) and ``ssh``, whose stand-in runs what it is asked to in the home of
the server. ``kt machine add`` meets it for the first time; the page says that it is the
right one. KT starts the KT that lies there. In the middle of a long answer the line is
pulled, then the host is killed, and the answer comes to its end. The server is restarted
and is back. Left alone, KT there ends after the work and not in the middle of it. The same server under another login is told as such and taken away without
harm. It is removed with what KT put there, and comes back under its name. A person at the
terminal does the same with ktui.
"""

import json
import os
import signal
import stat
import sys

import psutil
import pytest

from kohakuterrarium.terminal.launch.ktui_remote import attach_cli
from tests.e2e._kt import Server, free_port
from tests.e2e._terminal import Screen, at_the_terminal
from tests.e2e.machines.joining.test_join import WHOLE, _begin, _machine, _names
from tests.helpers.machines.fake_ssh import FINGERPRINT, FakeServer
from tests.helpers.waiting import wait_until, wait_until_sync

pytestmark = [
    pytest.mark.timeout(400),
    pytest.mark.skipif(
        sys.platform == "win32", reason="KT takes the ssh of Windows itself there"
    ),
]

SSH = "/api/lab/ssh"


def _server(server: Server, name: str = "box") -> dict | None:
    rows = server.get(SSH)["servers"]
    return next((row for row in rows if row["name"] == name), None)


def _is(server: Server, state: str, name: str = "box") -> dict:
    def look() -> dict | None:
        row = _server(server, name)
        return row if row and row["state"] == state else None

    return wait_until_sync(look, what=f"{name}: {state}", timeout=120)


def _worker(box: FakeServer) -> dict:
    """The note of the one worker there, once it is alive."""

    def look() -> dict | None:
        notes = list(box.workers.glob("*/meeting.json"))
        note = json.loads(notes[0].read_text()) if len(notes) == 1 else None
        return note if note and psutil.pid_exists(note["pid"]) else None

    return wait_until_sync(look, what="the worker there")


def _makes(tmp_path):
    host = _machine(tmp_path / "host")
    # Its answer takes three times as long as KT there stays without work.
    box = FakeServer(tmp_path / "ssh", _machine(tmp_path / "box", delay=0.6))
    box.lead(host)
    return host, box


def test_a_server_becomes_a_machine_by_ssh_alone(tmp_path):
    host, box = _makes(tmp_path)
    page = free_port()
    with host.serve(port=page) as server:
        # Nobody is at a terminal to say that it is the right server.
        asks = host.run("machine", "add", "dev@box")
        assert asks.returncode == 1 and FINGERPRINT in asks.stdout
        new = _server(server)
        assert (new["state"], new["reason"]["key"]) == ("stopped", FINGERPRINT)
        assert not box.workers.exists()
        server.post(f"{SSH}/{new['id']}/key", {"key": FINGERPRINT})
        there = _is(server, "connected")["there"]
        assert there["command"] == str(box.kt.home / ".local/bin/kt")
        assert _names(server, "clients") == ["box"]

        # Nobody else there gets at the key or the socket, and no command line has it.
        first = _worker(box)
        (home,) = box.workers.iterdir()
        own = (home, home / "joined.json", os.path.dirname(first["socket"]))
        assert [stat.S_IMODE(os.stat(one).st_mode) & 0o077 for one in own] == [0, 0, 0]
        key = json.loads((home / "joined.json").read_text())["key"]
        assert key not in " ".join(psutil.Process(first["pid"]).cmdline())

        chat = _begin(server, box.kt, "box")
        box.cut()
        _is(server, "again")
        _is(server, "connected")
        server.kill()
    with host.serve(port=page) as server:
        _is(server, "connected")
        chat.server = server
        wait_until_sync(lambda: chat.shown() == WHOLE, what="its answer")
        assert _worker(box)["pid"] == first["pid"]

        # The server is off for a moment, and with it all that ran there.
        # Without its host and without work it stays for five seconds from now on.
        settings = json.dumps(
            {"client_name": "box", "ends_without_host_hours": 5 / 3600}
        )
        (home / "client.yaml").write_text(settings)
        box.turn(on=False)
        os.kill(first["pid"], signal.SIGKILL)
        box.cut()
        assert _is(server, "again")["reason"]["code"] in ("closed", "no_answer")
        box.turn(on=True)
        _is(server, "connected")
        assert _worker(box)["pid"] != first["pid"]
        wait_until_sync(lambda: chat.shown() == WHOLE, what="the answer from its disk")

        chat = _begin(server, box.kt, "box")
        server.kill()
        ended = lambda: not list(box.workers.glob("*/meeting.json"))
        wait_until_sync(ended, what="the end of a worker without work", timeout=60)
    with host.serve(port=page) as server:
        _is(server, "connected")
        chat.server = server
        # It had not ended in the middle of the answer.
        wait_until_sync(lambda: chat.shown() == WHOLE, what="the answer from its disk")

        server.post(SSH, {"text": "root@box"})
        rows = lambda: [
            r for r in server.get(SSH)["servers"] if r["text"] == "root@box"
        ]
        same = lambda: (rows()[0]["reason"] or {}).get("code") == "already"
        wait_until_sync(same, what="that it is the same server")
        server.post(f"{SSH}/{rows()[0]['id']}/remove", {"there": True})
        assert _is(server, "connected")["text"] == "dev@box"

        gone = host.run("machine", "remove", "box")
        assert gone.returncode == 0, gone.stderr
        assert (_names(server, "clients"), server.get(SSH)["servers"]) == ([], [])
        assert not box.workers.parent.exists()
        again = host.run("machine", "add", "dev@box")
        assert again.returncode == 0, again.stderr
        assert _names(server, "clients") == ["box"]
        # Removed among the machines, it is removed as a server too.
        (paired,) = server.get("/api/remote-access")["machines"]["machines"]
        server.http.delete(f"/api/remote-access/machines/{paired['id']}")
        wait_until_sync(lambda: not server.get(SSH)["servers"], what="its end here")
        wait_until_sync(ended, what="the end of its worker", timeout=60)

        # Removed while its line is away, it does not come back with the line.
        assert host.run("machine", "add", "dev@box").returncode == 0
        box.turn(on=False)
        box.cut()
        _is(server, "again")
        (paired,) = server.get("/api/remote-access")["machines"]["machines"]
        server.http.delete(f"/api/remote-access/machines/{paired['id']}")
        box.turn(on=True)
        wait_until_sync(lambda: not server.get(SSH)["servers"], what="its end here")
        wait_until_sync(ended, what="the end of its worker", timeout=60)
        assert _names(server, "clients") == []


def test_a_person_at_the_terminal_adds_a_server(tmp_path, monkeypatch):
    host, box = _makes(tmp_path)

    async def adds_and_removes(screen: Screen) -> None:
        def press(key: str) -> None:
            screen.app.inject({"key": key} if len(key) > 1 else {"text": key})

        await screen.shows("message bay")
        await screen.type("/machines")
        await screen.shows("a add a machine")
        press("a")
        await screen.shows("Add a server over SSH")
        press("enter")
        await screen.shows("Server: user@server")
        for sign in "dev@box":
            press(sign)
        press("enter")
        await screen.shows("It is this server", FINGERPRINT[-20:])
        press("enter")
        there = lambda: (_server(server) or {}).get("state") == "connected"
        await wait_until(there, what="box", timeout=90)
        await screen.shows("box is a machine of this KT now")
        await screen.shows("m change one")
        press("m")
        await screen.shows("Remove box and KT there")
        press("down")
        press("enter")
        gone = lambda: not server.get(SSH)["servers"]
        await wait_until(gone, what="box to be gone", timeout=60)
        press("esc")
        screen.enter("/exit")

    with host.serve() as server:
        for name in ("KT_CONFIG_DIR", "KT_SESSION_DIR"):
            monkeypatch.setenv(name, host.env[name])
        monkeypatch.setenv("KT_SERVER_URL", server.url)
        monkeypatch.setenv("LC_ALL", "C.UTF-8")
        body = {"config_path": str(host.home / "bay"), "pwd": str(host.work)}
        bay = server.post("/api/sessions/active/creature", body)["session_id"]
        with at_the_terminal(adds_and_removes):
            assert attach_cli(bay) == 0
        assert not box.workers.exists()
