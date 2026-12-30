"""E2E journey: computers of another network join by a code and a number.

All ends are real ``kt`` processes with homes of their own; the seams are the model
(``KT_TEST_LLM_SCRIPT``) and the tunnel, which leads to a port of this computer. A plain
``kt serve`` opens a way for machines. ``kt join`` brings two computers in, each with a
code of its own. The server starts again and its temporary address is another one: each
computer gets it by one command, after it saw that another KT is not its host, and its
creature goes on. A lost one is taken away while it is off and stays out; the other one
notices nothing, until it is taken away as well; later it leaves and comes back as itself.
With a fixed address nobody has to do anything after a restart. In ktui the same is done
without the page.
"""

import re

import httpx
import pytest

from kohakuterrarium.terminal.launch.ktui_remote import attach_cli
from tests.e2e._kt import Server, free_port
from tests.e2e._terminal import Screen, at_the_terminal
from tests.e2e.machines.test_comes_back import ASKED, STEPS
from tests.e2e.machines.joining.test_join import WHOLE, _begin, _machine, _names, _turn
from tests.helpers.waiting import wait_until, wait_until_sync

pytestmark = pytest.mark.timeout(400)

REMOTE = "/api/remote-access"
HOST = "tests.helpers.network.kt.tunnel"
# What a stranger at the address of machines may try; none of it is there.
CLOSED = (
    "/",
    "/api/sessions/active",
    "/api/lab/status",
    "/healthz",
    "/pair",
    "/hand/x",
)


def _open(server: Server, way: str = "cloudflare_quick") -> dict:
    """The side of the machines once ``way`` is open for them."""
    server.post(f"{REMOTE}/machines/open", {"way": way})
    return _side(server)


def _side(server: Server) -> dict:
    def look() -> dict | None:
        side = server.get(REMOTE)["machines"]
        return side if side["state"] == "open" else None

    return wait_until_sync(look, what="the way for machines")


def _joins(server: Server, kt, name: str):
    """A computer whose user types the command that the host shows, and is allowed."""
    side = _side(server)
    if side["code"] is None:
        side = server.post(f"{REMOTE}/machines/code", {})["machines"]
    _, *command = side["code"]["command"].split()
    worker = kt.start(*command, "--name", name)
    asks = wait_until_sync(lambda: server.get(REMOTE)["request"], what="the question")
    assert (asks["machine"], asks["device"]) == (True, name)
    wait_until_sync(
        lambda: re.search(rf"^\s+{asks['number']}$", worker.said(), re.M),
        what="the same number there",
    )
    server.post(f"{REMOTE}/requests/{asks['id']}", {"allow": True})
    _is_there(server, name)
    return worker


def _is_there(server: Server, name: str) -> None:
    wait_until_sync(lambda: name in _names(server, "clients"), what=name, timeout=90)


def _remove(server: Server, name: str) -> bool:
    """Take a computer away; whether it can still come in with the pass code."""
    (mine,) = [m for m in _side(server)["machines"] if m["name"] == name]
    gone = server.http.delete(f"{REMOTE}/machines/{mine['id']}").json()
    assert name not in [m["name"] for m in gone["machines"]["machines"]]
    return bool(gone["knows_code"])


def test_computers_of_another_network_are_paired_and_taken_away(tmp_path):
    host, desk, lamp = (_machine(tmp_path / n) for n in ("host", "desk", "lamp"))
    host.command = desk.command = lamp.command = HOST
    page = free_port()
    with host.serve(port=page) as server:
        first = _open(server)["address"]
        wrong = desk.run("join", first, "AAAA-AAAA")
        assert (wrong.returncode, desk.run("join").returncode) == (1, 0)
        with _joins(server, desk, "desk") as at_desk:
            with _joins(server, lamp, "lamp"):
                for path in CLOSED:
                    assert httpx.get(first + path).status_code in (401, 403, 404), path
                chat = _begin(server, desk, "desk")
                server.kill()
            with host.serve(port=page) as server:
                assert _names(server, "clients") == []
                again = _open(server)
                known = {m["name"]: m["connected"] for m in again["machines"]}
                assert known == {"desk": False, "lamp": False}
                second = again["address"]
                assert second != first
                stranger = _machine(tmp_path / "stranger")
                stranger.command = HOST
                with stranger.serve() as other:
                    elsewhere = _open(other)["address"]
                    assert desk.run("join", elsewhere).returncode == 1
                assert desk.run("join", second).returncode == 0
                _is_there(server, "desk")
                assert at_desk.process.poll() is None
                chat.server = server
                wait_until_sync(lambda: chat.shown() == WHOLE, what="its answer")

                # The lamp was lost while it was off; who found it starts it.
                assert not _remove(server, "lamp")
                with lamp.start("join", second) as found:
                    told = lambda: "removed at" in lamp.run("join").stdout
                    wait_until_sync(told, what="the end of the lamp", timeout=60)
                    assert _names(server, "clients") == ["desk"]
                    chat.say("Still there?")
                    heard = lambda: "Still there?" in chat.shown()
                    wait_until_sync(heard, what="the desk")

                    _remove(server, "desk")
                    assert _names(server, "clients") == []
                    told = lambda: "removed at" in desk.run("join").stdout
                    wait_until_sync(told, what="the end of the desk", timeout=60)
                    assert (at_desk.process.poll(), found.process.poll()) == (None,) * 2
                    # The process that waits is a machine again once it is let in anew.
                    _joins(server, desk, "desk").process.wait(30)
                    assert at_desk.process.poll() is None
                    assert "desk" not in _names(server, "away")

                    # Who left and comes back is no second computer.
                    desk.run("join", "--leave")
                    assert _side(server)["machines"] == []
                    at_desk.kill()
                    with _joins(server, desk, "desk"):
                        rows = _side(server)["machines"]
                        assert [m["name"] for m in rows] == ["desk"]


def test_a_fixed_address_brings_the_computers_back_by_itself(tmp_path):
    host, desk = _machine(tmp_path / "host"), _machine(tmp_path / "desk")
    host.command = desk.command = HOST
    host.env["KT_TEST_FIXED_PORT"] = str(free_port())
    page = free_port()
    with host.serve(port=page) as server:
        _open(server, "cloudflare_fixed")
        with _joins(server, desk, "desk"):
            chat = _begin(server, desk, "desk")
            server.kill()
            with host.serve(port=page) as server:
                _is_there(server, "desk")
                chat.server = server
                wait_until_sync(lambda: chat.shown() == WHOLE, what="its answer")
                assert chat.shown()[: len(ASKED)] == ASKED and len(STEPS) == 30


def test_a_person_at_the_terminal_lets_a_computer_in_and_out(tmp_path, monkeypatch):
    host, desk = _machine(tmp_path / "host"), _machine(tmp_path / "desk")
    host.command = desk.command = HOST
    workers = []

    async def lets_it_in_and_out(screen: Screen) -> None:
        def side() -> dict:
            return server.get(REMOTE)["machines"]

        def press(key: str) -> None:
            screen.app.inject({"key": key} if len(key) > 1 else {"text": key})

        await screen.shows("message bay")
        await screen.type("/machines")
        await screen.shows("a add a machine")
        press("a")
        await screen.shows("Add one from another network")
        press("up")
        press("enter")
        await screen.shows("Temporary Cloudflare address")
        press("enter")
        await wait_until(lambda: side()["code"], what="the code", timeout=60)
        line = side()["code"]["command"]
        await screen.shows(line)
        _, *command = line.split()
        workers.append(desk.start(*command, "--name", "desk"))
        await screen.shows("desk asks to join and must show", "Same number, allow")
        assert server.get(REMOTE)["request"]["number"] in screen
        press("y")
        await screen.shows("desk: connected")
        press("m")
        await screen.shows("Remove desk for good")
        press("down")
        press("enter")
        await wait_until(lambda: not side()["machines"], what="desk to be gone")
        await screen.shows("n make a new pass code")
        press("n")
        code = lambda: server.get("/api/lab/joining/token")["token"]
        await wait_until(lambda: code() != known, what="another pass code")
        press("esc")
        await wait_until(
            lambda: "Machines" not in "\n".join(screen.app.screen()), what="the input"
        )
        screen.enter("/exit")

    with host.serve() as server:
        # The desk was a machine of the home network once.
        at = _turn(server, on=True, place="here", port=free_port())["address"]
        known = server.get("/api/lab/joining/token")["token"]
        with desk.start("client", "--host", at, "--token", known, "--name", "desk"):
            _is_there(server, "desk")
        for name in ("KT_CONFIG_DIR", "KT_SESSION_DIR"):
            monkeypatch.setenv(name, host.env[name])
        monkeypatch.setenv("KT_SERVER_URL", server.url)
        monkeypatch.setenv("LC_ALL", "C.UTF-8")
        body = {"config_path": str(host.home / "bay"), "pwd": str(host.work)}
        bay = server.post("/api/sessions/active/creature", body)["session_id"]
        try:
            with at_the_terminal(lets_it_in_and_out):
                assert attach_cli(bay) == 0
        finally:
            for worker in workers:
                worker.kill()
    assert len(workers) == 1
