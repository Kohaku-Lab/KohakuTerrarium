"""E2E journey: a machine loses its line, and the conversation goes on at both ends.

The host and the worker are real ``kt`` processes with homes of their own; the only seam
is the model (``KT_TEST_LLM_SCRIPT``). The worker is in the middle of a long answer when
the cable is pulled. It ends the answer alone, while the user resumes the conversation on
the host and says something else. Then the line is there again, with the same process or
with one that was started anew. The user sees one conversation: their own part as before,
one line about the other one, and that one whole on the branch the line names. A picture
that the worker still had to send is "away" until then and there afterwards. If nothing
was said on the host, the conversation goes on with the whole answer. Until something is
said, a line tells who was answering. All the time the user can read what is kept beside
the talk, and delete it, and read what a sub-agent said and did. A creature that waits
for something still does after its session was stopped and opened again, and it has its
timer, what was pinned for it and the files it was told of.
"""

import socket
import threading
from contextlib import ExitStack, contextmanager, suppress

import pytest
from kohakuvault import KVault

from kohakuterrarium.core.conversation.file_note import notes_at_their_turn
from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.session.history.replay import (
    replay_conversation,
    select_live_event_ids,
)
from kohakuterrarium.session.store import SessionStore
from tests.e2e._kt import Kt, Server, free_port
from tests.helpers.machines.session_files import without_a_way
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(300)

TOKEN = "for-this-test"
PICTURE = b"drawn on the desk"
STEPS = [f"step {n:02}, " for n in range(1, 31)]
ASKED = ["Hi", "Hello.", "Do all the steps"]
FIRED = "fired at 1250"
KEPT = {
    "texts": {"Shopping": "flour", "Old list": "sugar"},
    "notes": {"taste": "taste of bay", "budget": "budget of bay"},
    "pad": {"taste": "taste of bay"},
}


PIN_TOOL = """
from kohakuterrarium.core.conversation.pinned import pin_message
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult


class PinIt(BaseTool):
    needs_context = True
    tool_name = "pin_it"
    description = "Pin a text for good, or say what is pinned."
    execution_mode = ExecutionMode.DIRECT

    async def _execute(self, args, context=None):
        if text := args.get("text"):
            pin_message(context.agent, "rule", "user", text)
        pins = context.agent.controller.pinned.pinned()
        return ToolResult(output=str([pin.content for _, pin in pins]))
"""


class Cable:
    """A TCP line to ``port`` that can be pulled and plugged in again.

    While ``passes`` is not set, it stays open and nothing comes through.
    """

    def __init__(self, port: int) -> None:
        self._to = port
        self._ends: list[socket.socket] = []
        self.plugged = True
        self.passes = threading.Event()
        self.passes.set()
        self._door = socket.create_server(("127.0.0.1", 0))
        self.port = self._door.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def pull(self) -> None:
        self.plugged = False
        for end in self._ends:
            with suppress(OSError):
                end.shutdown(socket.SHUT_RDWR)
            end.close()
        self._ends.clear()

    def __enter__(self):
        return self

    def __exit__(self, *_exc) -> None:
        self._door.close()
        self.passes.set()
        self.pull()

    def _accept(self) -> None:
        with suppress(OSError):
            while True:
                near, _ = self._door.accept()
                if not self.plugged:
                    near.close()
                    continue
                far = socket.create_connection(("127.0.0.1", self._to))
                self._ends += [near, far]
                for one, other in ((near, far), (far, near)):
                    threading.Thread(
                        target=self._carry, args=(one, other), daemon=True
                    ).start()

    def _carry(self, one: socket.socket, other: socket.socket) -> None:
        with suppress(OSError):
            while data := one.recv(65536):
                self.passes.wait()
                other.sendall(data)
        with suppress(OSError):
            other.shutdown(socket.SHUT_RDWR)


def _said(events: list[dict], branches: dict[int, int]) -> list[str]:
    messages = replay_conversation(events, branch_view=branches)
    told = [m["content"] for m in messages if m["role"] != "system"]
    return [text for text in told if not text.startswith("[system]")]


class Chat:
    """What a page of the server shows of the one creature of a session."""

    def __init__(self, server: Server, session_id: str) -> None:
        self.server, self.session_id = server, session_id

    def say(self, text: str) -> None:
        self.server.post(
            f"/api/sessions/{self.session_id}/creatures/bay/input",
            {"content": text, "event_id": text},
        )

    def ask(self, text: str) -> None:
        """Say something, and wait until the turn about it has ended."""
        ends = self._ends()
        self.say(text)
        wait_until_sync(lambda: self._ends() > ends, what=f"the end of {text!r}")

    def _ends(self) -> int:
        return [e["type"] for e in self.page()["events"]].count("processing_end")

    def results(self) -> list[str]:
        """What the tools answered."""
        events = self.page()["events"]
        return [
            str(e.get("output") or e.get("error"))
            for e in events
            if e["type"] == "tool_result"
        ]

    def triggers(self) -> list[tuple[str, str]]:
        path = f"/api/sessions/{self.session_id}/creatures/bay/triggers"
        return [(t["trigger_id"], t["trigger_type"]) for t in self.server.get(path)]

    def command(self, name: str, args: str = "") -> str:
        """What a command of the user answers."""
        path = f"/api/sessions/{self.session_id}/creatures/bay/command"
        return self.server.post(path, {"command": name, "args": args})["output"]

    def page(self) -> dict:
        path = f"/api/sessions/{self.session_id}/creatures/bay/history"
        answer = self.server.http.get(path)
        return answer.json() if answer.status_code == 200 else {"events": []}

    def read(self) -> list[dict]:
        """The conversation as the model reads it."""
        path = f"/api/sessions/{self.session_id}/creatures/bay/history"
        return self.server.get(path, stream="snapshot")["messages"]

    def shown(self) -> list[str]:
        page = self.page()
        view = {int(turn): one for turn, one in (page.get("branch_view") or {}).items()}
        return _said(page["events"], view)

    def _notes(self, kind: str) -> list[dict]:
        page = self.page()
        view = {int(turn): one for turn, one in (page.get("branch_view") or {}).items()}
        live = select_live_event_ids(page["events"], branch_view=view)
        shown = [e for e in page["events"] if e.get("event_id") in live]
        rows = notes_at_their_turn(shown, view)
        return [e for e in rows if e["type"] == "file_note" and e["kind"] == kind]

    def lines(self) -> list[dict]:
        """The lines about what the desk did alone."""
        return self._notes("away")

    def left_by(self) -> list[tuple[str, bool]]:
        """Who was answering the last question, and whether that may still come."""
        assert not self._notes("cut_off"), "one line about it is enough"
        return [(one["machine"], one["waits"]) for one in self._notes("answering")]


def _said_in(path) -> list[str]:
    store = SessionStore.open_readonly(path)
    try:
        return _said(store.get_events("bay"), {})
    finally:
        store.close(update_status=False)


def _results_in(path) -> str:
    """What the tools brought, by the file of the machine they ran on."""
    store = SessionStore.open_readonly(path)
    try:
        events = store.get_events("bay")
        return "\n".join(str(e) for e in events if e["type"] == "tool_result")
    finally:
        store.close(update_status=False)


def _has_all(desk: Kt) -> bool:
    """Whether the file of the desk has the whole long answer."""
    [path] = desk.sessions(".kohakutr")
    return _said_in(path)[-1] == "".join(STEPS)


class Machines:
    """A host and a worker, ``desk``, whose cable was pulled in the middle of an answer."""

    def __init__(
        self, server: Server, host: Kt, desk: Kt, cable: Cable, join: tuple
    ) -> None:
        self.server, self.desk, self.cable, self._join = server, desk, cable, join
        self._host = host
        self.worker = desk.start(*join)
        self.chat: Chat | None = None

    def connected(self, name: str = "desk") -> bool:
        clients = self.server.get("/api/lab/status")["clients"]
        return name in [one["node_id"] for one in clients]

    def begin(self, folder, mate=None) -> None:
        """Talk to a creature on the desk until its cable is pulled.

        With ``mate`` a second creature, on the host, is in one team with it.
        """
        wait_until_sync(self.connected, what="the desk", timeout=90)
        made = self.server.post(
            "/api/sessions/active/creature",
            {
                "config_path": str(folder),
                "pwd": str(self.desk.work),
                "on_node": "desk",
            },
        )
        chat = self.chat = Chat(self.server, made["session_id"])
        chat.say("Hi")
        wait_until_sync(lambda: chat.shown() == ["Hi", "Hello."], what="Hello")
        self._keep()
        (self.desk.work / "list.txt").write_text("on the desk", encoding="utf-8")
        assert (self.kept(), self.file()) == (KEPT, "on the desk")
        if mate:
            self._join_team(made, mate)
        chat.say("Do all the steps")
        wait_until_sync(lambda: chat.shown() == ASKED, what="the question")
        wait_until_sync(self._host_has_question, what="the question on the host")
        self.cable.pull()
        wait_until_sync(lambda: not self.connected(), what="the desk to be away")
        [path] = self.desk.sessions(".kohakutr")
        artifacts_folder(path).mkdir(exist_ok=True)
        (artifacts_folder(path) / "cat.png").write_bytes(PICTURE)

    def _host_has_question(self) -> bool:
        """Whether the question is in the host's own copy; the page reads the desk."""
        [path] = self._host.sessions(f"{self.chat.session_id}.kohakutr")
        return _said_in(path)[:3] == ASKED

    def _join_team(self, made: dict, mate) -> None:
        body = {"config_path": str(mate), "pwd": str(mate), "on_node": "_host"}
        other = self.server.post("/api/sessions/active/creature", body)
        ends = [one["creatures"][0]["creature_id"] for one in (made, other)]
        self.team = {one["session_id"]: end for one, end in zip((made, other), ends)}
        path = f"/api/sessions/topology/{made['session_id']}/connect"
        wire = {"sender": ends[0], "receiver": ends[1], "channel": "team"}
        self.server.post(path, wire)

    def _keep(self) -> None:
        """Have the user put two texts and two notes beside the talk."""
        session = f"/api/sessions/{self.chat.session_id}"
        for title, content in KEPT["texts"].items():
            text = {"kind": "doc", "title": title, "content": content}
            self.server.post(f"{session}/creatures/bay/pearls", text)
        for name, where in (("taste", "session"), ("budget", "team")):
            note = {"name": name, "text": f"{name} of bay", "where": where}
            path = f"{session}/creatures/bay/memory"
            self.server.http.put(path, json=note).raise_for_status()

    def pearls(self) -> dict[str, tuple[str, str]]:
        """The address and the newest version of each text, by its title."""
        session = f"/api/sessions/{self.chat.session_id}"
        lists = self.server.get(f"{session}/pearls")["creatures"].items()
        [(creature, found)] = [one for one in lists if one[1]["pearls"]]
        assert self.server.get(f"{session}/creatures/bay/pearls") == found
        at = f"{session}/creatures/{creature}/pearls"
        return {
            one["title"]: (
                f"{at}/{one['pearl_id']}",
                one["versions"][-1]["version_id"],
            )
            for one in found["pearls"]
        }

    def kept(self) -> dict:
        """The texts and the notes, as a page reads them."""
        session = f"/api/sessions/{self.chat.session_id}"
        texts = {}
        for title, (path, version) in self.pearls().items():
            one = f"{path}/versions/{version}"
            texts[title] = self.server.get(one)["text"]
            content = self.server.http.get(f"{one}/content").content
            assert content.decode() == texts[title]
        memory = self.server.get(f"{session}/creatures/bay/memory")["notes"]
        pad = self.server.get(f"{session}/creatures/bay/scratchpad")
        return {
            "texts": texts,
            "notes": {note["name"]: note["text"] for note in memory},
            "pad": pad,
        }

    def drives(self) -> int:
        """How the server answers for the drives, of which it has a copy."""
        path = f"/api/sessions/{self.chat.session_id}/drives"
        return self.server.http.get(path).status_code

    def picture(self, name: str = "cat.png") -> bytes | str:
        """What the page gets for a picture: its bytes, or why there are none."""
        path = f"/api/sessions/{self.chat.session_id}/artifacts/{name}"
        answer = self.server.http.get(path)
        if answer.status_code == 200:
            return answer.content
        return answer.json().get("code") or "missing"

    def file(self) -> str:
        """What the page gets for a file of the folder the creature works in."""
        where = {"session": self.chat.session_id, "creature": "bay"}
        params = {"path": "list.txt", **where}
        answer = self.server.http.get("/api/files/read", params=params).json()
        return answer.get("content") or answer["code"]

    def as_known_last(self) -> list[tuple[str, str]]:
        """The creatures of the session, and where they were, while it is away."""
        path = f"/api/sessions/active/{self.chat.session_id}/away"
        answer = self.server.http.get(path)
        rows = answer.json().get("creatures", []) if answer.is_success else []
        return [(one["name"], one["home_node"]) for one in rows]

    def resume_here(self, node: str = "_host") -> None:
        path = f"/api/sessions/{self.chat.session_id}/resume"
        assert not without_a_way(self.desk.home, self.chat.session_id)
        assert (self.picture(), self.kept(), self.drives()) == ("away", KEPT, 200)
        assert (self.as_known_last(), self.file()) == ([("bay", "desk")], "away")
        self.server.post(path, {"on_node": node})
        assert (self.picture(), self.chat.shown()) == ("away", ASKED)
        assert self.chat.left_by() == [("desk", True)]
        assert (self.kept(), self.drives()) == (KEPT, 200)
        assert self.as_known_last() == []

    def plug_in(self, *, restarted: bool = False) -> None:
        """Plug the cable in once the desk ended the answer."""
        wait_until_sync(lambda: _has_all(self.desk), what="all steps", timeout=60)
        if restarted:
            self.start_anew()
        self.cable.plugged = True
        wait_until_sync(self.connected, what="the desk", timeout=90)

    def start_anew(self) -> None:
        """End the process of the desk by force, and start another one."""
        self.worker.kill()
        self.worker = self.desk.start(*self._join)

    def come_back(self, *, restarted: bool = False) -> dict:
        """Have the desk back after the user resumed elsewhere; the line about it."""
        self.plug_in(restarted=restarted)
        wait_until_sync(lambda: self.picture() == PICTURE, what="the picture")
        wait_until_sync(self.chat.lines, what="the line", timeout=90)
        [line] = self.chat.lines()
        assert (self.picture(), self.picture("dog.png")) == (PICTURE, "missing")
        assert self.kept() == KEPT
        return line


@contextmanager
def _two_machines(host: Kt, desk: Kt):
    door = free_port()
    options = ("--dev", "--mode", "lab-host", "--lab-token", TOKEN)
    options += ("--lab-bind", f"127.0.0.1:{door}")
    with host.serve(*options) as server, Cable(door) as cable:
        address = ("--host", f"ws://127.0.0.1:{cable.port}", "--token", TOKEN)
        join = ("lab-client", *address, "--name", "desk")
        both = Machines(server, host, desk, cable, join)
        both.door = f"ws://127.0.0.1:{door}"
        try:
            yield both
        finally:
            both.worker.kill()


@contextmanager
def _in_the_middle_of_an_answer(tmp_path, process="same", *, team=False):
    host = Kt(tmp_path / "host", ["On the host now."] * 3)
    # Whether the creatures of the host have a process of their own.
    host.env["KT_NODE_PROCESS"] = process
    slow = {"response": "".join(STEPS), "delay_per_chunk": 0.25}
    desk = Kt(tmp_path / "desk", ["Hello.", slow])
    folder = desk.home / "bay"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: bay\nsystem_prompt: You help.\n", encoding="utf-8"
    )
    mate = desk.home / "perch" if team else None
    if mate:
        mate.mkdir()
        (mate / "config.yaml").write_text(
            "name: perch\nsystem_prompt: You help.\n", encoding="utf-8"
        )
    with _two_machines(host, desk) as both:
        both.begin(folder, mate)
        yield both


@pytest.mark.parametrize(
    ("restarted", "process"),
    [(False, "separate"), (True, "same")],
    ids=["runs on", "started anew"],
)
def test_a_conversation_that_went_on_at_both_ends_is_one(tmp_path, restarted, process):
    with _in_the_middle_of_an_answer(tmp_path, process) as both:
        server, chat = both.server, both.chat
        history = server.get(f"/api/sessions/{chat.session_id}/exchanges")
        assert [one["user"] for one in history["exchanges"]] == [ASKED[0], ASKED[2]]
        [row] = server.get("/api/sessions", refresh="true")["sessions"]
        assert (row["turn_count"], row["last_user"]) == (2, ASKED[2])
        both.resume_here()
        chat.say("Go on here")
        wait_until_sync(lambda: chat.shown()[-1] == "On the host now.", what="the host")
        here = chat.shown()
        assert here[:3] == ASKED and "Go on here" in here and not chat.left_by()

        line = both.come_back(restarted=restarted)
        assert (line["machine"], line["turn"], line["messages"]) == ("desk", 2, 1)
        assert chat.shown() == here
        assert len(server.get("/api/sessions", refresh="true")["sessions"]) == 1

        turn, branch = line["last"]
        typed = f"/api/sessions/{chat.session_id}/creatures/bay/command"
        server.post(typed, {"command": "branch", "args": f"{turn} {branch}"})
        assert chat.shown() == [*ASKED, "".join(STEPS)]
        server.post(typed, {"command": "branch", "args": f"2 {line['here']}"})
        assert chat.shown() == here
        chat.say("And now?")
        wait_until_sync(
            lambda: chat.shown() == [*here, "And now?", "On the host now."],
            what="the next answer",
        )


@pytest.mark.parametrize(
    ("again", "node"),
    [(False, "_host"), (True, "_host"), (True, "shelf")],
    ids=["nothing", "answers again", "answers again on a third machine"],
)
def test_it_goes_on_with_the_whole_answer_unless_it_wrote_one(tmp_path, again, node):
    third = Kt(tmp_path / "shelf", ["On the host now."] * 3)
    with _in_the_middle_of_an_answer(tmp_path) as both, ExitStack() as running:
        server, chat = both.server, both.chat
        if node == "shelf":
            join = ("lab-client", "--host", both.door, "--token", TOKEN)
            running.enter_context(third.start(*join, "--name", node))
            wait_until_sync(lambda: both.connected(node), what=node, timeout=90)
        both.resume_here(node)
        if again:
            path = f"/api/sessions/{chat.session_id}/creatures/bay/regenerate"
            server.post(path, {})
            wait_until_sync(
                lambda: chat.shown()[-1] == "On the host now.", what="the host"
            )
        here = chat.shown()
        assert bool(chat.left_by()) == (not again)

        line = both.come_back()
        whole = [*ASKED, "".join(STEPS)]
        assert chat.shown() == (here if again else whole)
        assert (line["here"] is not None) == again and not chat.left_by()
        chat.say("And now?")
        wait_until_sync(
            lambda: chat.shown()[-2:] == ["And now?", "On the host now."],
            what="the next answer",
        )
        assert chat.shown()[:-2] == (here if again else whole)


def test_the_turn_of_a_machine_that_was_killed_waits_for_the_user(tmp_path):
    """What a command brought while the creature wrote, unknown to the host, is read once."""
    done = tmp_path / "done"
    command = f"until [ -f '{done.as_posix()}' ]; do sleep 0.05; done; echo {FIRED}"
    (tmp_path / "glaze.txt").write_text("celadon", encoding="utf-8")
    calls = [
        ["bash", {"command": command, "run_in_background": True}],
        ["read", {"path": str(tmp_path / "glaze.txt")}],
    ]
    script = [
        {"response": "I fire it.", "match": ASKED[2], "calls": calls},
        {"response": "".join(STEPS), "delay_per_chunk": 0.25},
        {"response": "It is fired.", "match": "And now?"},
    ]
    host, desk = Kt(tmp_path / "host", ["OK"]), Kt(tmp_path / "desk", script)
    folder = desk.home / "bay"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: bay\nsystem_prompt: You help.\ntool_format: native\n"
        "tools: [{name: bash}, {name: read}]\n",
        encoding="utf-8",
    )
    with _two_machines(host, desk) as both:
        server = both.server
        wait_until_sync(both.connected, what="the desk", timeout=90)
        where = {"pwd": str(desk.work), "on_node": "desk"}
        made = server.post(
            "/api/sessions/active/creature", {"config_path": str(folder), **where}
        )
        chat = both.chat = Chat(server, made["session_id"])
        chat.say(ASKED[2])
        [path] = wait_until_sync(lambda: desk.sessions(".kohakutr"), what="its file")
        wait_until_sync(lambda: "celadon" in _results_in(path), what="the glaze")
        both.cable.pull()
        wait_until_sync(lambda: not both.connected(), what="the desk to be away")
        done.touch()
        wait_until_sync(lambda: FIRED in _results_in(path), what="the command")
        assert not _has_all(desk), "the answer was over too early"
        # Its own file may lack the last rows, which only the host has then.
        both.start_anew()
        both.cable.plugged = True

        def left_open() -> list[dict]:
            [row] = server.get("/api/sessions/open")
            return row["cut_off"]

        wait_until_sync(left_open, what="the turn that was cut off", timeout=90)
        [cut] = left_open()
        assert (cut["creatures"], cut["unexpected"]) == (["bay"], True)
        assert not cut["crashed"] and "".join(STEPS) not in chat.shown()
        chat.ask("And now?")
        read = [str(one["content"]) for one in chat.read()]
        assert "It is fired." in read[-1] and "\n".join(read).count(FIRED) == 1


def test_what_is_kept_beside_the_talk_is_there_without_its_machine(tmp_path):
    with _in_the_middle_of_an_answer(tmp_path, team=True) as both:
        server = both.server
        assert both.kept() == KEPT
        for session_id in both.team:
            found = server.get(f"/api/sessions/{session_id}/pearls")["creatures"]
            assert set(found) == set(both.team.values())
        listed = both.pearls()
        path, version = listed["Shopping"]
        mine = {"based_on": version, "content": "flour, eggs"}
        refused = server.http.post(f"{path}/versions", json=mine)
        assert (refused.status_code, "desk" in refused.text) == (404, True)
        gone = server.http.delete(listed["Old list"][0]).json()
        assert (gone["node"], gone["node_waits"]) == ("desk", True)
        assert [one["title"] for one in gone["pearls"]] == ["Shopping"]
        left = {**KEPT, "texts": {"Shopping": "flour"}}
        assert both.kept() == left

        both.plug_in()
        whole = [*ASKED, "".join(STEPS)]
        wait_until_sync(lambda: both.chat.shown() == whole, what="the answer")
        wait_until_sync(lambda: both.kept() == left, what="the deletion")
        server.post(f"{path}/versions", mine)
        assert both.kept() == {**KEPT, "texts": {"Shopping": "flour, eggs"}}


def _works(both: Machines) -> list[set[str]]:
    """How each sub-agent run ends, as a page of the running and one of the saved
    session reads it."""
    session_id, server = both.chat.session_id, both.server
    events = both.chat.page()["events"]
    jobs = {e["job_id"] for e in events if e["type"] == "subagent_call"}
    ways = (
        (f"/api/sessions/{session_id}/creatures/bay/subagents/conversation", {}),
        (f"/api/sessions/{session_id}/subagents/conversation", {"parent": "bay"}),
    )
    found = []
    for path, params in ways:
        answers = [server.http.get(path, params={"job_id": j, **params}) for j in jobs]
        talks = [one.json()["messages"] if one.is_success else [] for one in answers]
        found.append({talk[-1]["content"] if talk else "nothing" for talk in talks})
    return found


def test_the_work_of_a_sub_agent_is_there_without_its_machine(tmp_path):
    """Also that of a machine which went on alone while the host did the same."""
    work = "looked at a shelf; " * 60_000
    slow = {"chunk_size": 1, "delay_per_chunk": 0.1}
    more = "One moment, please. " * 4 + "[/explore]survey more[explore/]"
    script = [
        {"response": "[/explore]survey it all[explore/]", "match": "Look around"},
        {"response": work, "match": "survey it all", "chunk_size": 4000},
        {"response": "Going on.", "match": "Go on"},
        {"response": more, "match": "Look again", **slow},
        {"response": "seen at the desk", "match": "survey more"},
        {
            "response": "[/wake_later]\n@@seconds=3600\n@@note=look at the kiln\n"
            "[wake_later/]",
            "match": "Wait for it",
        },
        {
            "response": "[/add_timer]\n@@interval=36000\n@@prompt=turn the vase\n"
            "[add_timer/]\n[/pin_it]\n@@text=never open the door\n[pin_it/]",
            "match": "Remember",
        },
        {"response": "[/pin_it]\n[pin_it/]", "match": "What is pinned"},
        {
            "response": "[/read]\n@@path=glazes.txt\n[read/]",
            "match": "Read the glazes",
        },
        "All is well.",
    ]
    here = [
        {"response": "[/explore]survey here[explore/]", "match": "Look here"},
        {"response": "seen at the host", "match": "survey here"},
        "The host is done.",
    ]
    host, desk = Kt(tmp_path / "host", here), Kt(tmp_path / "desk", script)
    folder = desk.home / "bay"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: bay\nsystem_prompt: You help.\ntool_format: bracket\n"
        "subagents:\n  - name: explore\n    type: builtin\n"
        "tools:\n  - {name: read, type: builtin}\n  - {name: add_timer, type: trigger}\n"
        "  - {name: pin_it, type: custom, module: ./pins.py, class: PinIt}\n",
        encoding="utf-8",
    )
    (folder / "pins.py").write_text(PIN_TOOL, encoding="utf-8")
    glazes = desk.home / "cellar" / "glazes.txt"
    glazes.parent.mkdir()
    glazes.write_text("celadon", encoding="utf-8")
    with _two_machines(host, desk) as both:
        server = both.server
        wait_until_sync(both.connected, what="the desk", timeout=90)
        where = {"pwd": str(desk.work), "on_node": "desk"}
        made = server.post(
            "/api/sessions/active/creature", {"config_path": str(folder), **where}
        )
        chat = both.chat = Chat(server, made["session_id"])
        chat.ask(f"The recipes are in {glazes}")
        chat.ask("Remember two things")
        [timer] = chat.triggers()
        chat.say("Look around")
        wait_until_sync(lambda: chat.shown()[-1:] == ["All is well."], what="the end")
        assert _works(both) == [{work}, {work}]
        assert "is on" in chat.command("persistent", "on")
        chat.say("Wait for it")
        wait_until_sync(
            lambda: "look at the kiln" in chat.command("persistent"), what="the wake"
        )
        wait_until_sync(lambda: chat.shown()[-1:] == ["All is well."], what="its end")

        chat.command("compact")
        wait_until_sync(
            lambda: "compact_complete" in [e["type"] for e in chat.page()["events"]],
            what="the summary",
        )
        [copy] = host.sessions(".kohakutr")
        wait_until_sync(lambda: _runs_in(copy) == 1, what="the copy", timeout=60)
        with _before_it_had_runs(copy):
            assert _works(both) == [{work}, {work}]
            both.cable.pull()
            wait_until_sync(lambda: not both.connected(), what="the desk to be away")
            path = f"/api/sessions/{chat.session_id}/subagents/conversation"
            which = {"parent": "bay", "name": "explore", "run": 0}
            missing = server.http.get(path, params=which)
            assert (missing.status_code, "desk" in missing.text) == (404, True)
        assert _works(both) == [{work}, {work}]

        both.cable.plugged = True
        wait_until_sync(both.connected, what="the desk", timeout=90)
        server.http.delete(f"/api/sessions/active/{chat.session_id}").raise_for_status()
        server.post(f"/api/sessions/{chat.session_id}/resume", {"on_node": "desk"})
        assert "look at the kiln" in chat.command("persistent")
        assert chat.triggers() == [timer]
        chat.ask("What is pinned")
        assert "never open the door" in chat.results()[-1]
        chat.ask("Read the glazes")
        assert "cellar" in chat.results()[-1]
        chat.say("Go on")
        wait_until_sync(lambda: chat.shown()[-1] == "Going on.", what="the desk")
        assert _works(both) == [{work}, {work}]
        sent = [path for path in desk.sessions(".kohakutr") if "resume" in path.parts]
        saved = copy.stat().st_size - len(work) / 2
        assert sent and all(path.stat().st_size < saved for path in sent)

        chat.say("Look again")
        wait_until_sync(lambda: chat.shown()[-1] == "Look again", what="the question")
        both.cable.pull()
        wait_until_sync(lambda: not both.connected(), what="the desk to be away")
        server.post(f"/api/sessions/{chat.session_id}/resume", {"on_node": "_host"})
        chat.say("Look here")
        wait_until_sync(
            lambda: chat.shown()[-1] == "The host is done.", what="the host"
        )
        assert _works(both) == [{work, "seen at the host"}] * 2
        wait_until_sync(lambda: max(map(_runs_in, sent)) == 2, what="the desk's work")
        both.cable.plugged = True
        wait_until_sync(chat.lines, what="the line", timeout=90)
        every = {work, "seen at the host", "seen at the desk"}
        wait_until_sync(lambda: _works(both) == [every, every], what="the work there")
        assert chat.shown()[-1] == "The host is done."


@contextmanager
def _before_it_had_runs(path):
    """A session file without its sub-agent runs, which it has again afterwards."""
    runs = KVault(str(path), table="subagents")
    try:
        kept = {key: runs[key] for key in list(runs.keys())}
        for key in kept:
            del runs[key]
        yield
        for key, value in kept.items():
            runs[key] = value
    finally:
        runs.close()


def _runs_in(path) -> int:
    store = SessionStore.open_readonly(path)
    try:
        return len(store.list_subagent_runs())
    finally:
        store.close(update_status=False)
