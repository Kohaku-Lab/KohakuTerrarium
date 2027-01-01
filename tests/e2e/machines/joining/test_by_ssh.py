"""E2E journey: a server becomes a machine by the SSH login of its user alone.

All ends are real ``kt`` processes with homes of their own; the seams are the model
(``KT_TEST_LLM_SCRIPT``) and ``ssh``, whose stand-in runs what it is asked to in the home of
the server. ``kt machine add`` meets it for the first time; the page says that it is the
right one. KT starts the KT that lies there. In the middle of a long answer the line is
pulled, then the host is killed, and the answer comes to its end. The server is restarted
and is back. Left alone, KT there ends after the work and not in the middle of it. The same
server under another login is told as such and taken away without harm. It is disconnected,
works on, and gives what it wrote before it is removed with what KT put there; then it comes
back under its name. A person at the terminal does the same with ktui. A server that wants a
password gets a key by one line in a terminal.
"""

import json
import os
import shutil
import signal
import stat
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

import psutil
import pytest

from kohakuterrarium.terminal.launch.ktui_remote import attach_cli
from tests.e2e._kt import Kt, Server, free_port
from tests.e2e._terminal import Screen, at_the_terminal
from tests.e2e.machines.test_comes_back import STEPS, Chat, _said_in
from tests.e2e.machines.joining.test_join import WHOLE, _begin, _machine, _names
from tests.helpers.machines.fake_ssh import FINGERPRINT, FakeServer
from tests.helpers.waiting import wait_until, wait_until_sync

pty = pytest.importorskip("pty", reason="there are no such terminals on Windows")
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


def _saved(host: Kt, chat: Chat) -> list[str]:
    """What the file of this computer has of a conversation that runs nowhere now."""
    [path] = [
        one
        for one in host.sessions(".kohakutr")
        if one.name.startswith(chat.session_id)
    ]
    return _said_in(path)


def _parts(file: Path) -> list[bytes]:
    """What is in a session file and its journals, which come and go while it is open."""
    found = []
    for path in (
        file,
        *(file.with_name(file.name + end) for end in ("-wal", "-journal")),
    ):
        with suppress(FileNotFoundError):
            found.append(path.read_bytes())
    return found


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

        # What it writes while it is disconnected comes over before it is deleted.
        wrote = lambda: {
            file.name.partition(".")[0]
            for file in box.workers.rglob("*.kohakutr")
            if any(STEPS[-1].encode() in part for part in _parts(file))
        }
        log = home / "worker.log"
        ends = lambda: log.read_text(encoding="utf-8").count("the worker ends")
        told, ended_before = wrote(), ends()
        chat = _begin(server, box.kt, "box")
        server.post("/api/lab/clients/box/disconnect", {})
        _is(server, "off")
        before = chat.shown()
        wait_until_sync(
            lambda: wrote() - told, what="the whole answer there", timeout=60
        )
        assert chat.shown() == before != WHOLE
        box.turn(on=False)
        kept = host.run("machine", "remove", "box")
        assert (kept.returncode, "--anyway" in kept.stdout) == (1, True), kept.stderr
        assert wrote() - told and _is(server, "off")
        # Nobody needs the worker for five seconds, so it ends just when the host comes.
        wait_until_sync(
            lambda: ends() > ended_before, what="its end by itself", timeout=60
        )
        box.turn(on=True)
        gone = host.run("machine", "remove", "box")
        last = log.read_text(encoding="utf-8")[-4000:] if log.exists() else ""
        assert gone.returncode == 0, f"{gone.stderr}\n{last}"
        assert _saved(host, chat) == WHOLE
        assert (_names(server, "clients"), server.get(SSH)["servers"]) == ([], [])
        assert not box.workers.parent.exists()
        again = host.run("machine", "add", "dev@box")
        assert again.returncode == 0, again.stderr
        assert _names(server, "clients") == ["box"]
        # Of an answer that a removal cuts off, what was written stays.
        chat = _begin(server, box.kt, "box")
        assert host.run("machine", "remove", "box").returncode == 0
        begun = "".join(_saved(host, chat)[3:]).strip()
        assert begun and begun != WHOLE[3].strip() and WHOLE[3].startswith(begun)
        assert host.run("machine", "add", "dev@box").returncode == 0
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


def _types(host: Kt, *args: str, password: str) -> tuple[int, str]:
    """Run a command in a terminal of its own, where ``password`` is typed once; its
    result and what the terminal showed."""
    pid, terminal = pty.fork()
    if pid == 0:
        os.chdir(host.work)
        os.execvpe(host.argv(*args)[0], host.argv(*args), host.env)
    shown, typed = b"", False
    with suppress(OSError):
        while data := os.read(terminal, 4096):
            shown += data
            if not typed and b"password: " in shown:
                typed = True
                os.write(terminal, f"{password}\n".encode())
    status = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
    os.close(terminal)
    return status, shown.decode("utf-8", "replace")


@pytest.mark.skipif(shutil.which("ssh-keygen") is None, reason="there is no ssh-keygen")
def test_one_line_puts_a_key_at_a_server_that_wants_a_password(tmp_path):
    host, box = _makes(tmp_path)
    box.want("open sesame")
    # A key that opens with a passphrase only is no help to KT, and stays as it is.
    locked, own = box.folder / "id_rsa", box.folder / "id_ed25519"
    subprocess.run(
        ["ssh-keygen", "-q", "-t", "rsa", "-N", "mine alone", "-f", str(locked)],
        check=True,
    )
    before = locked.read_bytes()
    there = box.kt.home / ".ssh" / "authorized_keys"
    there.parent.mkdir(mode=0o700)
    there.write_text("ssh-ed25519 AAAAsomebody else")
    with host.serve() as server:
        new = server.post(SSH, {"text": "dev@box"})["id"]
        _is(server, "stopped")
        server.post(f"{SSH}/{new}/key", {"key": FINGERPRINT})
        row = lambda: (_server(server)["reason"] or {}).get("code") == "key_wanted"
        wait_until_sync(row, what="the line for a key")
        line = _server(server)["reason"]["do"]
        assert line.startswith("kt machine add dev@box")

        status, _shown = _types(host, *line.split()[1:], password="wrong")
        assert (status, len(there.read_text().splitlines())) == (1, 1)
        made = own.read_bytes()
        status, shown = _types(host, *line.split()[1:], password="open sesame")
        assert status == 0, shown
        assert _names(server, "clients") == ["box"]
        assert (locked.read_bytes(), own.read_bytes()) == (before, made)
        public = own.with_suffix(".pub").read_text().split()[1]
        others, mine = there.read_text().splitlines()
        assert (others, public in mine) == ("ssh-ed25519 AAAAsomebody else", True)

        # No key is enough for a server that asks for a second factor each time.
        box.want_a_code()
        box.cut()
        asks = lambda: (_server(server)["reason"] or {}).get("code") == "asks_always"
        wait_until_sync(asks, what="the word that a key is not enough")
        assert _server(server)["reason"]["do"] == ""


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
