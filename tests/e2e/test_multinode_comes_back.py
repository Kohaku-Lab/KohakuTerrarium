"""E2E journey: a machine loses its line, and the conversation goes on at both ends.

The host and the worker are real ``kt`` processes with homes of their own; the only seam
is the model (``KT_TEST_LLM_SCRIPT``). The worker is in the middle of a long answer when
the cable is pulled. It ends the answer alone, while the user resumes the conversation on
the host and says something else. Then the line is there again, with the same process or
with one that was started anew. The user sees one conversation: their own part as before,
one line about the other one, and that one whole on the branch the line names. If nothing
was said on the host, the conversation goes on with the whole answer.
"""

import socket
import threading
from contextlib import contextmanager, suppress

import pytest

from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.store import SessionStore
from tests.e2e._kt import Kt, Server, free_port
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(300)

TOKEN = "for-this-test"
STEPS = [f"step {n:02}, " for n in range(1, 31)]
ASKED = ["Hi", "Hello.", "Do all the steps"]


class Cable:
    """A TCP line to ``port`` that can be pulled and plugged in again."""

    def __init__(self, port: int) -> None:
        self._to = port
        self._ends: list[socket.socket] = []
        self.plugged = True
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

    @staticmethod
    def _carry(one: socket.socket, other: socket.socket) -> None:
        with suppress(OSError):
            while data := one.recv(65536):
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

    def page(self) -> dict:
        path = f"/api/sessions/{self.session_id}/creatures/bay/history"
        answer = self.server.http.get(path)
        return answer.json() if answer.status_code == 200 else {"events": []}

    def shown(self) -> list[str]:
        page = self.page()
        view = {int(turn): one for turn, one in page.get("branch_view", {}).items()}
        return _said(page["events"], view)

    def lines(self) -> list[dict]:
        return [e for e in self.page()["events"] if e["type"] == "file_note"]


def _has_all(desk: Kt) -> bool:
    """Whether the file of the desk has the whole long answer."""
    [path] = desk.sessions(".kohakutr")
    store = SessionStore.open_readonly(path)
    try:
        return _said(store.get_events("bay"), {})[-1] == "".join(STEPS)
    finally:
        store.close(update_status=False)


class Machines:
    """A host and a worker, ``desk``, whose cable was pulled in the middle of an answer."""

    def __init__(self, server: Server, desk: Kt, cable: Cable, join: tuple) -> None:
        self.server, self.desk, self.cable, self._join = server, desk, cable, join
        self.worker = desk.start(*join)
        self.chat: Chat | None = None

    def connected(self) -> bool:
        clients = self.server.get("/api/lab/status")["clients"]
        return [one["node_id"] for one in clients] == ["desk"]

    def begin(self, folder) -> None:
        """Talk to a creature on the desk until its cable is pulled."""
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
        chat.say("Do all the steps")
        wait_until_sync(lambda: chat.shown() == ASKED, what="the question")
        self.cable.pull()
        wait_until_sync(lambda: not self.connected(), what="the desk to be away")

    def resume_here(self) -> None:
        path = f"/api/sessions/{self.chat.session_id}/resume"
        self.server.post(path, {"on_node": "_host"})

    def come_back(self, *, restarted: bool = False) -> dict:
        """Plug the cable in once the desk ended the answer; the line about it."""
        wait_until_sync(lambda: _has_all(self.desk), what="all steps", timeout=60)
        if restarted:
            self.worker.kill()
            self.worker = self.desk.start(*self._join)
        self.cable.plugged = True
        wait_until_sync(self.chat.lines, what="the line", timeout=90)
        [line] = self.chat.lines()
        return line


@contextmanager
def _in_the_middle_of_an_answer(tmp_path, process="same"):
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
    door = free_port()
    options = ("--dev", "--mode", "lab-host", "--lab-token", TOKEN)
    options += ("--lab-bind", f"127.0.0.1:{door}")
    with host.serve(*options) as server, Cable(door) as cable:
        address = ("--host", f"ws://127.0.0.1:{cable.port}", "--token", TOKEN)
        join = ("lab-client", *address, "--name", "desk")
        both = Machines(server, desk, cable, join)
        try:
            both.begin(folder)
            yield both
        finally:
            both.worker.kill()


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
        assert here[:3] == ASKED and "Go on here" in here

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


@pytest.mark.parametrize("again", [False, True], ids=["nothing", "answers again"])
def test_the_host_goes_on_with_the_whole_answer_unless_it_wrote_one(tmp_path, again):
    with _in_the_middle_of_an_answer(tmp_path) as both:
        server, chat = both.server, both.chat
        both.resume_here()
        if again:
            path = f"/api/sessions/{chat.session_id}/creatures/bay/regenerate"
            server.post(path, {})
            wait_until_sync(
                lambda: chat.shown()[-1] == "On the host now.", what="the host"
            )
        here = chat.shown()

        line = both.come_back()
        whole = [*ASKED, "".join(STEPS)]
        assert chat.shown() == (here if again else whole)
        assert (line["here"] is not None) == again
        chat.say("And now?")
        wait_until_sync(
            lambda: chat.shown()[-2:] == ["And now?", "On the host now."],
            what="the next answer",
        )
        assert chat.shown()[:-2] == (here if again else whole)
