"""E2E journey: other machines may join by a switch, while the server runs.

Both ends are real ``kt`` processes with homes of their own; the only seam is the model
(``KT_TEST_LLM_SCRIPT``). A plain ``kt serve`` is told to let machines in. The command of
the page brings one. The user switches it off while a creature on each machine is in the
middle of a long answer: the other machine is away, both answers come to their end, and
once it is on again the machine is back with its answer. A restart keeps the choice, and a
start with ``--mode lab-host`` counts more than it.
"""

import platform
import socket

import pytest

from tests.e2e._kt import Kt, Server, free_port
from tests.e2e.machines.test_comes_back import ASKED, STEPS, Chat
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(300)

SWITCH = "/api/lab/joining"
WHOLE = [*ASKED, "".join(STEPS)]


def _turn(server: Server, **values) -> dict:
    answer = server.http.put(SWITCH, json=values)
    answer.raise_for_status()
    return answer.json()


def _machine(home, *, delay: float = 0.2) -> Kt:
    slow = {"response": "".join(STEPS), "delay_per_chunk": delay}
    kt = Kt(home, ["Hello.", slow])
    folder = home / "bay"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: bay\nsystem_prompt: You help.\n", encoding="utf-8"
    )
    return kt


def _names(server: Server, which: str) -> list[str]:
    return [one["node_id"] for one in server.get("/api/lab/status")[which]]


def _begin(server: Server, kt: Kt, node: str) -> Chat:
    """A creature on ``node`` that has just begun a long answer."""
    body = {"config_path": str(kt.home / "bay"), "pwd": str(kt.work), "on_node": node}
    made = server.post("/api/sessions/active/creature", body)
    chat = Chat(server, made["session_id"])
    chat.say("Hi")
    wait_until_sync(lambda: chat.shown() == ASKED[:2], what="Hello")
    chat.say(ASKED[2])
    wait_until_sync(lambda: chat.shown()[2:] != [], what="the question")
    return chat


def test_a_switch_lets_machines_in_and_parts_from_them(tmp_path):
    host, desk = _machine(tmp_path / "host"), _machine(tmp_path / "desk")
    name, page, port = platform.node().strip(), free_port(), free_port()
    with host.serve(port=page) as server:
        assert server.get(SWITCH)["state"] == "closed"
        assert server.http.get(f"{SWITCH}/token").status_code == 409
        with socket.create_server(("127.0.0.1", port)):
            taken = _turn(server, on=True, place="here", port=port)
            assert (taken["state"], taken["reason"]) == ("waiting", "port_in_use")
            assert server.http.get("/readyz").status_code == 200
        opened = _turn(server, on=True)
        assert (opened["state"], opened["address"]) == (
            "open",
            f"ws://127.0.0.1:{port}",
        )
        token = server.get(f"{SWITCH}/token")["token"]
        join = ("client", "--host", opened["address"], "--token", token)
        with desk.start(*join) as worker:
            wait_until_sync(
                lambda: name in _names(server, "clients"), what=name, timeout=90
            )
            there = _begin(server, desk, name)
            here = _begin(server, host, "_host")
            now = server.get(SWITCH)
            assert (now["machines"], now["creatures"]) == (1, 1)

            assert _turn(server, on=False)["state"] == "closed"
            assert (_names(server, "clients"), _names(server, "away")) == ([], [name])
            with pytest.raises(OSError):
                socket.create_connection(("127.0.0.1", port), timeout=5)
            wait_until_sync(lambda: here.shown() == WHOLE, what="the answer here")
            assert worker.process.poll() is None
            assert there.shown() != WHOLE

            assert _turn(server, on=True)["address"] == opened["address"]
            wait_until_sync(lambda: there.shown() == WHOLE, what="its answer")
            assert name in _names(server, "clients")

            server.kill()
            with host.serve(port=page) as server:
                assert server.get(SWITCH)["address"] == opened["address"]
                wait_until_sync(
                    lambda: name in _names(server, "clients"), what=name, timeout=90
                )
                _turn(server, on=False)
    with host.serve(port=page) as server:
        assert server.get(SWITCH)["state"] == "closed"
        assert _names(server, "away") == [name]
    given = f"127.0.0.1:{free_port()}"
    with host.serve("--mode", "lab-host", "--lab-bind", given) as server:
        now = server.get(SWITCH)
        assert (now["state"], now["given"], now["address"]) == (
            "open",
            True,
            f"ws://{given}",
        )
        refused = server.http.put(SWITCH, json={"on": False})
        assert refused.json()["detail"]["error"] == "given_at_start"
