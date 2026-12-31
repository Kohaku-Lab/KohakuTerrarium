"""E2E journey: what a session waits for, stopped and resumed on one machine after another.

The host and two workers are real ``kt`` processes with homes of their own. The creature
has a goal, an input that waited for its turn when the session was stopped, and it was
stopped by the user. Each is as it was wherever the session is resumed: on the same
worker, on another one, on the host, and on a worker again. While the machine is away the
goal can still be read. Deleting the session leaves nothing of it on any machine.
"""

from contextlib import ExitStack

import pytest

from tests.e2e._kt import Kt, Server, free_port
from tests.helpers.machines.session_files import without_a_way
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(300)

TOKEN = "for-this-test"
SCRIPT = [
    {"match": "Slowly", "response": "word " * 400, "delay_per_chunk": 0.2},
    {"match": "Watch it", "response": "It is watched."},
    "Noted.",
]
GOAL = "watch the deploy"
WAITS = "And this waits"


class Session:
    """The session of one creature, ``bay``, as a page of the host shows it."""

    def __init__(self, server: Server, session_id: str) -> None:
        self.server, self.at = server, f"/api/sessions/{session_id}"
        self.active = f"/api/sessions/active/{session_id}"
        self.bay = f"{self.at}/creatures/bay"

    def say(self, text: str) -> None:
        self.server.post(f"{self.bay}/input", {"content": text, "event_id": text})

    def typed(self) -> list[str]:
        events = self.server.get(f"{self.bay}/history")["events"]
        return [str(e["content"]) for e in events if e["type"] == "user_message"]

    def goals(self) -> list[str]:
        return [row["title"] for row in self.server.get(f"{self.at}/drives")["drives"]]

    def paused(self, goal: str) -> bool:
        """Whether the goal and its history can be read, and changed: it is paused, and goes on again."""
        at = f"{self.at}/drives/{goal}"
        assert self.server.get(f"{at}/audit")["audit"]
        states = []
        for status in ("paused", "active"):
            asked = {
                "target_status": status,
                "expected_revision": self.server.get(at)["revision"],
            }
            self.server.post(f"{at}/transition", asked)
            states.append(self.server.get(at)["status"])
        return states == ["paused", "active"]

    def unsent(self) -> bool:
        body = {"command": "unsent", "args": ""}
        return WAITS in self.server.post(f"{self.bay}/command", body)["output"]

    def runs(self) -> bool:
        [creature] = self.server.get(self.active)["creatures"]
        return creature["running"]

    def stop(self) -> None:
        self.server.http.delete(self.active).raise_for_status()

    def resume(self, kt: Kt, node: str) -> None:
        place = {"on_node": node, "pwd_override": str(kt.work)}
        self.server.post(f"{self.at}/resume", place)

    def waits_for(self) -> tuple[list[str], bool]:
        return self.goals(), self.unsent()


def test_a_session_waits_for_the_same_wherever_it_is_resumed(tmp_path):
    host = Kt(tmp_path / "host", SCRIPT)
    workers = {name: Kt(tmp_path / name, SCRIPT) for name in ("desk", "shelf")}
    folder = tmp_path / "bay"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: bay\nsystem_prompt: You help.\n", encoding="utf-8"
    )
    door = f"127.0.0.1:{free_port()}"
    lab = ("--mode", "lab-host", "--lab-token", TOKEN, "--lab-bind", door)
    with host.serve("--dev", *lab) as server, ExitStack() as running:

        def join(name: str):
            address = ("--host", f"ws://{door}", "--token", TOKEN, "--name", name)
            return running.enter_context(workers[name].start("lab-client", *address))

        def here(*names: str) -> None:
            def told() -> bool:
                clients = server.get("/api/lab/status")["clients"]
                return {one["node_id"] for one in clients} == set(names)

            wait_until_sync(told, what=str(names), timeout=90)

        join("desk")
        shelf = join("shelf")
        here("desk", "shelf")
        where = {"pwd": str(workers["desk"].work), "on_node": "desk"}
        made = server.post(
            "/api/sessions/active/creature", {"config_path": str(folder), **where}
        )
        session = Session(server, made["session_id"])
        goal = {"kind": "generic", "title": GOAL, "spec": {"prompt": "Watch it"}}
        kept = server.post(f"{session.at}/drives", goal)["drive_id"]
        session.say("Slowly")
        wait_until_sync(lambda: "Slowly" in session.typed(), what="the long answer")
        session.say(WAITS)
        session.stop()

        session.resume(workers["desk"], "desk")
        assert session.waits_for() == ([GOAL], True)
        assert session.runs()
        server.post(f"{session.bay}/stop", {})
        assert not session.runs()

        for node in ("desk", "shelf"):
            session.stop()
            session.resume(workers[node], node)
            assert session.waits_for() == ([GOAL], True), node
            assert not session.runs(), node
            assert session.paused(kept), node

        shelf.kill()
        here("desk")
        assert session.goals() == [GOAL]
        one = f"{session.at}/drives/{kept}"
        assert server.get(one)["spec"] == goal["spec"]
        assert server.get(f"{one}/audit")["audit"]
        assert server.get(one)["allowed_actions"] == []
        session.resume(host, "_host")
        assert session.waits_for() == ([GOAL], True)
        assert not session.runs()
        join("shelf")
        here("desk", "shelf")

        session.stop()
        session.resume(workers["desk"], "desk")
        assert session.waits_for() == ([GOAL], True)
        assert not session.runs()
        server.post(f"{session.bay}/start", {})
        assert session.runs()

        name = made["session_id"]
        assert not without_a_way(workers["desk"].home, name)
        session.stop()
        gone = server.http.delete(f"/api/sessions/{name}").raise_for_status().json()
        server.post("/api/sessions/deleted/delete", {"ids": [gone["aside"]]})

        def left() -> list:
            return [
                f for kt in (host, *workers.values()) for f in kt.sessions(".drives")
            ]

        wait_until_sync(lambda: not left(), what="every file of the goal to be gone")
