"""E2E journey: a user disconnects another machine, and has it back.

Both ends are real ``kt`` processes with homes of their own; the only seam is the model
(``KT_TEST_LLM_SCRIPT``). In the middle of an answer the machine is disconnected: the
answer goes on there, what is typed waits, and the machine stays off over a restart of
both sides. It is taken back at the host, and later on that machine itself, also after it
was taken off the list.
"""

import platform

import pytest

from tests.e2e._kt import Server, free_port
from tests.e2e.machines.test_comes_back import _has_all
from tests.e2e.machines.joining.test_join import WHOLE, _begin, _machine
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(300)


def _names(server: Server, which: str) -> list[str]:
    listed = server.get("/api/lab/status")[which]
    return [one if isinstance(one, str) else one["node_id"] for one in listed]


def _disconnect(server: Server) -> None:
    assert server.post("/api/lab/clients/desk/disconnect", {})["stays_off"] is True
    assert (_names(server, "clients"), _names(server, "disconnected")) == ([], ["desk"])


def _back(server: Server) -> None:
    wait_until_sync(
        lambda: _names(server, "clients") == ["desk"], what="desk", timeout=60
    )
    assert _names(server, "disconnected") == _names(server, "unlisted") == []


def test_a_machine_that_is_disconnected_stays_off_until_it_is_wanted_back(tmp_path):
    host, desk = _machine(tmp_path / "host"), _machine(tmp_path / "desk")
    door, port = f"127.0.0.1:{free_port()}", free_port()
    options = ("--dev", "--mode", "lab-host", "--lab-bind", door, "--lab-token", "code")
    join = ("client", "--host", f"ws://{door}", "--token", "code", "--name", "desk")
    desk.env["LC_ALL"] = "C.UTF-8"
    told = f"Disconnected at {platform.node()} by its user."

    with desk.start(*join) as worker:
        with host.serve(*options, port=port) as server:
            _back(server)
            there = _begin(server, desk, "desk")
            _disconnect(server)
            wait_until_sync(lambda: told in worker.said(), what="why it is off")
            assert "What runs here goes on." in worker.said()
            assert "kt service join --name desk" in worker.said()
            assert "is lost" not in worker.said()
            answered = server.post(
                f"/api/sessions/{there.session_id}/creatures/bay/input",
                {"content": "And now?", "event_id": "typed-while-off"},
            )
            assert answered["waiting"]["machine"] == "desk"
            wait_until_sync(lambda: _has_all(desk), what="the answer to go on there")
            status = desk.run("service", "status", "--client", "--name", "desk")
            assert told in status.stdout

        with host.serve(*options, port=port) as server:
            there.server = server
            assert _names(server, "disconnected") == ["desk"]
            worker.kill()
            with desk.start(*join) as again:
                wait_until_sync(lambda: told in again.said(), what="it to stay off")
                assert _names(server, "clients") == []

                server.post("/api/lab/clients/desk/connect-again", {})
                _back(server)
                wait_until_sync(
                    lambda: "And now?" in there.shown(),
                    what="what was typed",
                    timeout=60,
                )
                assert there.shown()[:4] == WHOLE

                _disconnect(server)
                other = desk.run("service", "join", "--name", "attic")
                assert other.returncode == 1
                assert "kt service join --name desk" in other.stderr
                assert desk.run("service", "join", "--name", "desk").returncode == 0
                _back(server)

                _disconnect(server)
                server.http.delete("/api/lab/clients/desk").raise_for_status()
                assert _names(server, "unlisted") == ["desk"]
                desk.run("service", "join", "--name", "desk")
                _back(server)
                refused = server.http.delete("/api/lab/clients/desk")
                assert refused.status_code == 409
                gone = desk.run("service", "join", "--name", "desk")
                assert gone.returncode == 1
