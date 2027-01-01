"""E2E journey: a session on another machine can do what one on this computer can.

A real server and a real worker, each with a home of its own; the only seam is the model.
The user does the same things with one session here and one on the desk: names it and its
channel, writes its summary, lets an answer go on in a new session, moves it to another
project, running and stopped. What the page then reads of both is the same. A creature on
the desk is told of its channel like one here. Then the worker is ended: its session stays
in the list as one that is away, with the question it asked, and runs again once the
worker does, with its open question.

A team that began on the desk is listed in the project it works in, and counted there,
from its start on, after both were started again, and where an older KT had named another
folder. It can be taken to another project.

A plugin that remembers its sessions hears the same of them on both machines: the user
put one away, then deleted it.

``/fork`` copies the whole team, wherever and at whichever of its creatures it is typed.

What the user sets for the whole KT holds on the desk too: how many creatures others may
start, and whether they ask before changes, wherever the user says so.
"""

import json
from contextlib import closing
from copy import copy
from pathlib import Path

import pytest
from kohakuvault import KVault
from websockets.sync.client import connect

from kohakuterrarium.studio.persistence.session_index import sidecar_path_for
from kohakuterrarium.studio.persistence.session_index.entry import SessionIndexEntry
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from tests.e2e._kt import Kt, Server, free_port, wait_until_free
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
GATED = (
    "name: bay\nsystem_prompt: You help.\ntool_format: bracket\ntools: [{name: bash}]\n"
    "plugins: [{name: permgate, options: {gated_tools: [bash]}}]\n"
)
TIDY = [
    {"match": f"Tidy {what}", "response": f"[/bash]\n@@command=echo {what}\n[bash/]"}
    for what in ("deck", "bilge", "hold", "mast", "sail")
]


class Session:
    """A session of one creature on ``node``, as a page of the server sees it."""

    def __init__(
        self,
        server: Server,
        kt: Kt,
        node: str,
        config: str = CONFIG,
        extra: dict[str, str] | None = None,
    ) -> None:
        self.server, self.node, self.kt, self.work = server, node, kt, kt.work
        folder = kt.home / "bay"
        folder.mkdir()
        for name, text in {"config.yaml": config, **(extra or {})}.items():
            (folder / name).write_text(text)
        self._begin()

    def another(self) -> "Session":
        """A new session of the same creature."""
        session = copy(self)
        session._begin()
        return session

    def _begin(self) -> None:
        folder = self.kt.home / "bay"
        body = {"config_path": str(folder), "pwd": str(self.work), "on_node": self.node}
        self._take(self.server.post("/api/sessions/active/creature", body))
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

    def asks_to_tidy(self, what: str) -> None:
        said = {"content": f"Tidy {what}", "event_id": what}
        self.server.post(f"{self.at}/input", said)

    def press(self, action: str) -> None:
        """Answer its one open question as the page does."""
        [asked] = self.row()["asks"]
        reply = {"type": "widget_msg", "event_id": asked["id"], "name": action}
        reply |= {"data": {}, "origin": "renderer", "confirm": f"press-{action}"}
        at = f"/ws/sessions/{self.id}/creatures/{self.creature}/chat"
        with connect(self.server.url.replace("http", "ws") + at) as page:
            page.send(json.dumps(reply))
            while json.loads(page.recv(20)).get("type") != "widget_ack":
                pass

    def has_tidied(self, what: str) -> bool:
        done = [one for one in self.events() if one["type"] == "tool_result"]
        return any(what in str(one["output"]) for one in done)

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
        [question] = waiting()["questions"]
        assert (question["text"], question["away_at"]) == ("Which pier?", DESK)
        assert waiting()["to_decide"] == 1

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


def _as_an_older_kt_left(host: Kt, desk: Kt) -> None:
    """Every file names the folder in which the desk was started, and the index too."""
    for kt in (host, desk):
        for path in kt.sessions(".kohakutr"):
            wait_until_free(path)
            with closing(KVault(str(path), table="meta")) as meta:
                meta.enable_auto_pack()
                meta["pwd"] = str(desk.work)
    with closing(SessionIndex(sidecar_path_for(host.home / "sessions"))) as index:
        for row in index.stored():
            kept = {name: row[name] for name in row if not name.startswith("_")}
            index.upsert(SessionIndexEntry.from_dict({**kept, "pwd": str(desk.work)}))
    with closing(KVault(str(index.path), table="meta")) as meta:
        meta.delete("teams_placed")


def test_a_team_elsewhere_is_listed_where_it_works(tmp_path):
    host, desk = (Kt(tmp_path / name, SCRIPT) for name in ("host", "desk"))
    for name in ("ann", "bob"):
        (host.home / "team" / name).mkdir(parents=True)
        (host.home / "team" / name / "config.yaml").write_text(
            f"name: {name}\nsystem_prompt: You help.\ntool_format: bracket\n"
        )
    recipe = host.home / "team" / "terrarium.yaml"
    recipe.write_text(
        "terrarium: {name: crew, creatures: ["
        "{name: ann, base_config: ./ann}, {name: bob, base_config: ./bob}]}\n"
    )
    door, port = f"127.0.0.1:{free_port()}", free_port()
    lab = ("--mode", "lab-host", "--lab-token", TOKEN, "--lab-bind", door)
    join = ("--host", f"ws://{door}", "--token", TOKEN, "--name", DESK)

    def team(server: Server) -> dict | None:
        rows = server.get("/api/sessions/open")
        return next((one for one in rows if one["config_name"] == "crew"), None)

    def places(server: Server) -> tuple[list, dict]:
        """Where the lists have the team, and how many sessions each project counts."""
        listed = [
            server.get("/api/sessions/open", **how) for how in ({}, {"running": True})
        ]
        projects = server.get("/api/projects")["projects"]
        counts = {Path(one["path"]).name: one["session_count"] for one in projects}
        rows = [one for rows in listed for one in rows if one["is_live"]]
        return [(one["project"] or {}).get("name") for one in rows], counts

    def is_in(server: Server, name: str) -> None:
        def says_so() -> bool:
            rows, counts = places(server)
            return rows == [name, name] and {k for k, n in counts.items() if n} == {
                name
            }

        wait_until_sync(says_so, what=f"every list to have it in {name}", timeout=60)

    def saved(server: Server) -> dict | None:
        rows = server.get("/api/sessions")["sessions"]
        return next((one for one in rows if one["pwd"] and one["node_id"]), None)

    def began(server: Server, name: str) -> dict:
        (desk.work / name).mkdir()
        return server.post(
            "/api/projects", {"path": str(desk.work / name), "node": DESK}
        )

    with host.serve(*lab, port=port) as server, desk.start("lab-client", *join):
        wait_until_sync(
            lambda: server.get("/api/lab/status")["clients"], what="the worker"
        )
        began(server, "shop")
        body = {"config_path": str(recipe), "pwd": str(desk.work / "shop")}
        made = server.post("/api/sessions/active/terrarium", {**body, "on_node": DESK})
        is_in(server, "shop")
        for one in made["creatures"]:
            at = f"/api/sessions/{made['session_id']}/creatures/{one['creature_id']}"
            server.post(f"{at}/chat", {"message": "hello"})
        wait_until_sync(lambda: saved(server), what="the copy of the host")
        assert Path(saved(server)["pwd"]).name == "shop"
        is_in(server, "shop")

    _as_an_older_kt_left(host, desk)
    with host.serve(*lab, port=port) as server:
        wait_until_sync(lambda: saved(server), what="the saved team")
        assert Path(saved(server)["pwd"]).name == "shop"
        with desk.start("lab-client", *join):
            wait_until_sync(
                lambda: (team(server) or {}).get("is_live"), what="it to come back"
            )
            is_in(server, "shop")
            blog = began(server, "blog")
            name = team(server)["saved_name"] or team(server)["runtime_id"]
            answer = server.http.put(
                f"/api/sessions/{name}/project", json={"project_id": blog["id"]}
            )
            assert answer.status_code < 300, answer.text
            is_in(server, "blog")


RECALL = """
import json
from dataclasses import asdict
from kohakuterrarium.modules.plugin import BasePlugin
from kohakuterrarium.utils.file.atomic import write_json


class Recall(BasePlugin):
    name = "recall"

    async def on_load(self, context):
        self.context = context

    async def on_turn_end(self, event, interrupted):
        file = self.context.data_dir() / "told.json"
        told = json.loads(file.read_text()) if file.exists() else {"sessions": {}}
        own = self.context.session_store.load_meta()["session_id"]
        said = [r.text for r in await self.context.conversation() if r.sender == "user"]
        known = await self.context.sessions({**told["sessions"], own: None})
        drives = [asdict(one) for one in await self.context.drives()]
        sessions = {one: asdict(info) for one, info in known.items()}
        told = {"said": said[-1:], "sessions": sessions, "drives": drives}
        write_json(file, told)
"""
REMEMBERS = (
    "name: bay\nsystem_prompt: You help.\nplugins:\n"
    "  - {name: recall, type: custom, module: ./recall.py, class: Recall}\n"
)


def test_a_plugin_hears_what_became_of_a_session_on_every_machine(tmp_path):
    host = Kt(tmp_path / "host", [{"response": "Noted."}])
    desk = Kt(tmp_path / "desk", [{"response": "Noted."}])
    door = f"127.0.0.1:{free_port()}"
    lab = ("--mode", "lab-host", "--lab-token", TOKEN, "--lab-bind", door)
    join = ("--host", f"ws://{door}", "--token", TOKEN, "--name", DESK)
    with host.serve(*lab) as server, desk.start("lab-client", *join):
        wait_until_sync(
            lambda: server.get("/api/lab/status")["clients"],
            what="the worker",
            timeout=60,
        )
        for kt, node in ((host, HERE), (desk, DESK)):
            told = kt.home / "kt" / "plugins" / "recall" / "told.json"

            def hears(session: Session, text: str) -> dict:
                """What the plugin is told at the end of the turn of ``text``."""
                session.say(text)

                def heard() -> dict | None:
                    found = json.loads(told.read_text()) if told.exists() else {}
                    return found if found.get("said") == [text] else None

                wait_until_sync(heard, what=text, timeout=60)
                return heard()

            first = Session(server, kt, node, REMEMBERS, extra={"recall.py": RECALL})
            [known] = hears(first, "plan the pier")["sessions"]
            command = {"command": "goal", "args": "Count the boats"}
            server.post(f"{first.at}/command", command)
            server.post(f"{first.at}/command", {"command": "goal", "args": "pause"})
            [goal] = hears(first, "how far are you")["drives"]
            assert (goal["kind"], goal["objective"], goal["status"]) == (
                "goal",
                "Count the boats",
                "paused",
            )
            name = first.saved or first.id
            first.stop()
            second = first.another()
            marks = "/api/sessions/marks"
            for text, hidden in (("second talk", False), ("put away", True)):
                second.put(marks, {"names": [name], "hidden": hidden})
                info = hears(second, text)["sessions"][known]
                assert (info["state"], info["hidden"]) == ("saved", hidden)
            gone = server.http.delete(f"/api/sessions/{name}")
            assert gone.status_code < 300, gone.text
            # It may come back, so what is known of it is kept.
            info = hears(second, "it is away")["sessions"][known]
            assert (info["state"], info["hidden"]) == ("saved", True)
            server.post("/api/sessions/deleted/delete", {"ids": [gone.json()["aside"]]})
            assert hears(second, "it is gone")["sessions"][known]["state"] == "deleted"


def _fork_as_the_page(server: Server, sid: str, creature: str) -> str:
    said = {"command": "fork", "args": "", "typed": "/fork"}
    at = f"/api/sessions/{sid}/creatures/{creature}/command"
    return server.post(at, said)["output"]


def _fork_in_the_chat(server: Server, sid: str, creature: str) -> str:
    at = f"/ws/sessions/{sid}/creatures/{creature}/chat"
    with connect(server.url.replace("http", "ws") + at) as page:
        page.send(json.dumps({"type": "input", "content": "/fork", "event_id": "f"}))
        while True:
            told = json.loads(page.recv(60))
            if told.get("activity_type") in ("command_result", "command_error"):
                return told["detail"]


def _fork_as_a_task(server: Server, sid: str, _creature: str) -> str:
    at = f"/api/sessions/{sid}/task"
    with server.http.stream("POST", at, json={"text": "/fork"}) as answer:
        lines = [json.loads(line) for line in answer.iter_lines() if line]
    return lines[-1]["done"]["answer"]


def test_fork_copies_the_whole_team_wherever_it_is_typed(tmp_path):
    host = Kt(tmp_path / "host", [{"response": "Noted."}])
    desk = Kt(tmp_path / "desk", [{"response": "Noted."}])
    pup = host.home / "pup"
    pup.mkdir()
    (pup / "config.yaml").write_text("name: pup\nsystem_prompt: You help.\n")
    body = f"@@config_path={pup}\n@@name=pup\n@@machine={DESK}"
    add = f"[/group_add_node]\n{body}\n[group_add_node/]"
    answers = [{"match": "Get help", "response": add}, {"response": "Noted."}]
    (host.home / "script.json").write_text(json.dumps({"script": answers}))
    door = f"127.0.0.1:{free_port()}"
    lab = ("--mode", "lab-host", "--lab-token", TOKEN, "--lab-bind", door)
    join = ("--host", f"ws://{door}", "--token", TOKEN, "--name", DESK)
    with host.serve(*lab) as server, desk.start("lab-client", *join):
        wait_until_sync(
            lambda: server.get("/api/lab/status")["clients"],
            what="the worker",
            timeout=60,
        )
        bay = Session(server, host, HERE)
        bay.say("Get help")

        def team() -> dict[str, str]:
            rows = server.get(f"/api/sessions/active/{bay.id}/creatures")
            return {one["name"]: one["creature_id"] for one in rows}

        wait_until_sync(lambda: len(team()) == 2, what="the helper", timeout=60)
        server.post(
            f"/api/sessions/{bay.id}/creatures/{team()['pup']}/chat",
            {"message": "look around"},
        )
        alone = Session(server, desk, DESK)
        alone.say("plan the pier")
        for sid, names in ((bay.id, team()), (alone.id, {"bay": alone.creature})):
            for name, creature in names.items():
                for fork in (_fork_as_the_page, _fork_in_the_chat, _fork_as_a_task):
                    said = fork(server, sid, creature)
                    assert "→ " in said, said
                    copy = Path(said.split("→ ")[1].splitlines()[0])
                    assert copy.is_relative_to(host.home), said
                    saved = copy.name.split(".kohakutr")[0]
                    has = server.get(f"/api/sessions/{saved}/summary")["agents"]
                    assert sorted(has) == sorted(names), (fork.__name__, name)

        _a_copy_of_a_team_runs_beside_it(server, host, bay, team)


def _a_copy_of_a_team_runs_beside_it(server, host, bay, team) -> None:
    """The team has two creatures here, so that its file has the name of its graph."""
    cove = host.home / "cove"
    cove.mkdir()
    (cove / "config.yaml").write_text("name: cove\nsystem_prompt: You help.\n")
    body = {"config_path": str(cove), "pwd": str(host.work)}
    other = server.post("/api/sessions/active/creature", body)["session_id"]
    topology = f"/api/sessions/topology/{bay.id}"
    server.post(f"{topology}/merge/{other}?channel=team", {})
    wait_until_sync(lambda: len(team()) == 3, what="the team of three", timeout=60)

    def chat(name: str, text: str) -> None:
        at = f"/api/sessions/{bay.id}/creatures/{team()[name]}/chat"
        server.post(at, {"message": text})

    def said(session: str) -> str:
        agents = server.get(f"/api/sessions/{session}/summary")["agents"]
        at = f"/api/sessions/{session}/history"
        return json.dumps([server.get(f"{at}/{one}") for one in agents])

    first = bay.id
    chat("pup", "for the first team")
    copied = _fork_as_the_page(server, bay.id, bay.creature).split("→ ")[1]
    copied = Path(copied.splitlines()[0]).name.split(".kohakutr")[0]
    bay.stop()
    ids = []
    for number in range(2):
        bay.id = server.post(f"/api/sessions/{copied}/resume", {})["instance_id"]
        ids.append(bay.id)
        wait_until_sync(lambda: len(team()) == 3, what="the copy", timeout=60)
        for name in team():
            chat(name, f"for the copy {number}")
        told = {"content": f"to all of the copy {number}"}
        server.post(f"/api/sessions/topology/{bay.id}/channels/team/send", told)
        assert "for the copy" not in said(first)
        assert said(copied).count(f'"for the copy {number}"') >= 3
        bay.stop()
    assert ids[0] == ids[1] != first
    bay.id = server.post(f"/api/sessions/{first}/resume", {})["instance_id"]
    wait_until_sync(lambda: len(team()) == 3, what="the first team", timeout=60)
    assert bay.id == first
    assert "for the copy" not in said(first)


def test_what_is_set_for_the_whole_kt_holds_on_the_desk(tmp_path):
    host, desk = (Kt(tmp_path / name, [*TIDY, "Done."]) for name in ("host", "desk"))
    door = f"127.0.0.1:{free_port()}"
    lab = ("--mode", "lab-host", "--lab-token", TOKEN, "--lab-bind", door)
    join = ("--host", f"ws://{door}", "--token", TOKEN, "--name", DESK)
    choice = host.home / "kt" / "approvals.json"
    # What the desk says for a KT of its own does not count.
    (desk.home / "kt" / "approvals.json").write_text('{"choice": "free"}')
    with host.serve(*lab) as server, desk.start("lab-client", *join):
        wait_until_sync(
            lambda: server.get("/api/lab/status")["clients"], what="desk", timeout=60
        )
        far, near = Session(server, desk, DESK, GATED), Session(
            server, host, HERE, GATED
        )
        both = far, near

        def open_questions() -> list[int]:
            return [one.row()["to_decide"] for one in both]

        def both_tidied(what: str) -> bool:
            return all(one.has_tidied(what) for one in both)

        for one in both:
            one.asks_to_tidy("deck")
        wait_until_sync(lambda: open_questions() == [1, 1], what="both to ask")
        far.press("never_ask")
        wait_until_sync(lambda: both_tidied("deck"), what="both to go on")

        # Taken back where it was said, both ask again; then it is said once more.
        ended = server.get(f"{far.at}/asking")["ended"]
        assert ended["reach"] == "all"
        back = f"{far.at}/asking/as-before"
        told = server.post(back, {"question": ended["question"]})
        assert (told["asks"], told["ended"]) == (True, None)
        for one in both:
            one.asks_to_tidy("bilge")
        wait_until_sync(lambda: open_questions() == [1, 1], what="both to ask again")
        near.press("never_ask")
        wait_until_sync(lambda: both_tidied("bilge"), what="both to go on again")
        for one in both:
            one.asks_to_tidy("hold")
        wait_until_sync(lambda: both_tidied("hold"), what="both to ask no more")
        assert open_questions() == [0, 0]

        # Chosen for the one on the desk, it asks alone.
        def on_the_desk() -> tuple[bool, str]:
            told = server.get(f"{far.at}/asking")
            return told["asks"], told["whose"]

        assert on_the_desk() == (False, "settings")
        far.put(f"{far.at}/asking", {"choice": "ask"})
        assert on_the_desk() == (True, "here")
        for one in both:
            one.asks_to_tidy("mast")
        wait_until_sync(lambda: sum(open_questions()) == 1, what="the one to ask")
        assert "free" in choice.read_text()

        # Said anew on the settings page, it holds for what is being asked there too.
        server.post("/api/setup/approvals", {"choice": "free"})
        wait_until_sync(lambda: both_tidied("mast"), what="both to go on at once")
        wait_until_sync(
            lambda: on_the_desk() == (False, "settings"), what="the desk to know"
        )

        # Asking again by the settings, the one on the desk alone is let go ahead.
        server.post("/api/setup/approvals", {"choice": "ask"})
        for choice_of_one, holds in (("settings", True), ("free", False)):
            far.put(f"{far.at}/asking", {"choice": choice_of_one})
            assert on_the_desk()[0] is holds
        for one in both:
            one.asks_to_tidy("sail")
        wait_until_sync(lambda: far.has_tidied("sail"), what="the desk to go ahead")
        wait_until_sync(lambda: open_questions() == [0, 1], what="the host to ask")
