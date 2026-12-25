"""E2E journey: a session on another machine can do what one on this computer can.

A real server and a real worker, each with a home of its own; the only seam is the model.
The user does the same things with one session here and one on the desk: names it and its
channel, writes its summary, lets an answer go on in a new session, moves it to another
project, running and stopped. What the page then reads of both is the same. A creature on
the desk is told of its channel like one here. Then the worker is ended: its session stays
in the list as one that is away, where nothing waits for the user, and runs again once the
worker does, with its open question.
"""

import json
from pathlib import Path

import pytest

from tests.e2e._kt import Kt, Server, free_port
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(300)

TOKEN = "for-this-test"
CONFIG = (
    "name: bay\nsystem_prompt: You help.\ntool_format: bracket\n"
    "tools: [{name: read}, {name: ask}]\n"
)
SCRIPT = [
    {"match": "ask me", "response": "[/ask]\n@@question=Which pier?\n[ask/]"},
    {"response": "Noted."},
]
HERE, DESK = "_host", "desk"


class Session:
    """A session of one creature on ``node``, as a page of the server sees it."""

    def __init__(self, server: Server, kt: Kt, node: str) -> None:
        self.server, self.node, self.work = server, node, kt.work
        folder = kt.home / "bay"
        folder.mkdir()
        (folder / "config.yaml").write_text(CONFIG)
        body = {"config_path": str(folder), "pwd": str(kt.work), "on_node": node}
        self._take(server.post("/api/sessions/active/creature", body))
        # A session here is saved under another name than it runs under.
        wait_until_sync(self.row, what="the session in the list")
        self.saved = self.row()["saved_name"]

    def _take(self, session: dict) -> None:
        self.id = session["session_id"]
        self.creature = session["creatures"][0]["creature_id"]

    @property
    def at(self) -> str:
        return f"/api/sessions/{self.id}/creatures/{self.creature}"

    def say(self, text: str) -> None:
        self.server.post(f"{self.at}/chat", {"message": text})

    def events(self) -> list[dict]:
        return self.server.get(f"{self.at}/history")["events"]

    def row(self) -> dict | None:
        """Its row among the open conversations."""
        rows = self.server.get("/api/sessions/open")
        return next((one for one in rows if one["runtime_id"] == self.id), None)

    def put(self, path: str, body: dict) -> dict:
        answer = self.server.http.put(path, json=body)
        assert answer.status_code < 300, answer.text
        return answer.json()

    def project_at(self, name: str) -> dict:
        folder = self.work / name
        folder.mkdir()
        node = "" if self.node == HERE else self.node
        return self.server.post("/api/projects", {"path": str(folder), "node": node})

    def stop(self) -> None:
        answer = self.server.http.delete(f"/api/sessions/active/{self.id}")
        assert answer.status_code < 300, answer.text

    def resume(self, name: str, node: str) -> None:
        body = {"on_node": node} if node else {}
        sid = self.server.post(f"/api/sessions/{name}/resume", body)["instance_id"]
        self._take(self.server.get(f"/api/sessions/active/{sid}"))


def _one_life(session: Session) -> dict:
    """Do with a session what a user does; gives what the page reads afterwards."""
    server, seen = session.server, {}
    session.say("plan the harbour")
    session.say("and the pier")
    topology = f"/api/sessions/topology/{session.id}"
    server.post(f"{topology}/channels", {"name": "team", "description": "d"})
    listen = {"channel": "team", "direction": "listen"}
    server.post(f"{topology}/creatures/{session.creature}/wire", listen)
    renamed = server.post(f"{topology}/channels/team/rename", {"name": "crew"})
    seen["channel"] = renamed["name"], server.get(f"{topology}/channels/crew")["name"]
    session.say("anything new?")
    slips = [one["slip_text"] for one in session.events() if one["type"] == "slip"]
    seen["told of the team"] = any("## Working with the group" in one for one in slips)

    session.put(f"/api/sessions/{session.saved}/title", {"title": "Harbour plan"})
    text = {"text": "about a pier"}
    session.put(f"/api/sessions/{session.saved}/summary/text", text)
    session.say("go on")
    row = session.row()
    seen["row"] = row["title"], row["summary"], row["summary_source"]
    again = server.post(f"/api/sessions/{session.saved}/summary/refresh", {})["summary"]
    wait_until_sync(
        lambda: session.row()["summary"] == again["text"], what="the new summary"
    )
    seen["summary"] = again["source"], again["at_turn"]

    # The first answer goes on in a session of its own, on the same machine.
    first, first_creature = session.id, session.creature
    fork = server.post(f"/api/sessions/{session.saved}/fork", {"at_turn": 1})
    assert fork["on_node"] == ("" if session.node == HERE else session.node)
    session.resume(fork["name"], fork["on_node"])
    said = json.dumps(session.events())
    seen["fork"] = "plan the harbour" in said, "and the pier" in said
    assert session.row()["node_id"] == session.node
    listed = [one["name"] for one in server.get("/api/sessions")["sessions"]]
    assert listed.count(fork["name"]) == 1 and listed.count(session.saved) == 1
    session.stop()
    session.id, session.creature = first, first_creature

    # To another project while it runs, and to a third while it is stopped.
    running, stopped = session.project_at("sub"), session.project_at("quay")
    project = f"/api/sessions/{session.saved}/project"
    session.put(project, {"project_id": running["id"]})
    wait_until_sync(
        lambda: Path(session.row()["pwd"]) == session.work / "sub", what="the move"
    )
    assert session.row()["project"]["id"] == running["id"]
    session.stop()
    session.put(project, {"project_id": stopped["id"]})
    session.resume(session.saved, "" if session.node == HERE else session.node)
    folder = server.get(f"{session.at}/working-dir")["pwd"]
    seen["moved"] = Path(folder).relative_to(session.work).as_posix()
    return seen


def test_a_session_elsewhere_does_what_one_here_does(tmp_path):
    host, desk = (Kt(tmp_path / name, SCRIPT) for name in ("host", "desk"))
    door = f"127.0.0.1:{free_port()}"
    lab = ("--mode", "lab-host", "--lab-token", TOKEN, "--lab-bind", door)
    join = ("--host", f"ws://{door}", "--token", TOKEN, "--name", DESK)
    with host.serve(*lab) as server:

        def is_there() -> bool:
            status = server.get("/api/lab/status")
            return any(one["node_id"] == DESK for one in status["clients"])

        with desk.start("lab-client", *join):
            wait_until_sync(is_there, what="the worker", timeout=60)
            far = Session(server, desk, DESK)
            assert _one_life(far) == _one_life(Session(server, host, HERE))
            far.say("ask me")
            wait_until_sync(lambda: far.row()["to_decide"] == 1, what="the question")

        # Its machine is gone: it stays where it was, and says why it does not run.
        wait_until_sync(lambda: not is_there(), what="the worker to be gone")
        name = far.saved or far.id

        def waiting() -> dict | None:
            rows = server.get("/api/sessions/open")
            return next((one for one in rows if one["saved_name"] == name), None)

        def is_away() -> bool:
            row = waiting()
            return bool(row) and not row["is_live"] and row["stop_reason"] == "away"

        wait_until_sync(is_away, what="the session as one that is away")
        assert waiting()["title"] == "Harbour plan"
        assert (waiting()["to_decide"], waiting()["questions"]) == (0, [])

        with desk.start("lab-client", *join):

            def runs() -> bool:
                row = far.row() or waiting()
                assert row, "it is missing until it is back"
                return row["is_live"]

            wait_until_sync(runs, what="the session to run again", timeout=60)

            def asks() -> bool:
                row = far.row() or waiting()
                return [one["text"] for one in row["questions"]] == ["Which pier?"]

            wait_until_sync(asks, what="the question of before")
            far.stop()
            wait_until_sync(asks, what="the question of the stopped session")

        def answerable() -> list:
            return [one["text"] for one in waiting()["questions"]]

        # Stopped by its user, and its machine gone after that.
        wait_until_sync(lambda: not answerable(), what="nothing to answer there")
        with desk.start("lab-client", *join):
            wait_until_sync(answerable, what="the question again", timeout=60)
