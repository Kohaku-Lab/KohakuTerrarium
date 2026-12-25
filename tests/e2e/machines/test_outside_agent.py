"""E2E journey: a creature that is driven by a program of its machine, stopped and resumed.

The host and two workers are real ``kt`` processes with homes of their own. The program
keeps its conversations in files of its machine, as Claude Code and others do. After its
session was stopped it goes on with its conversation. Resumed on the other machine, where
that is not, it begins a new one and the chat says so; a resume in which nobody spoke
changes nothing. With both machines away the host goes on with it as the user's own.
"""

from contextlib import ExitStack

import pytest

from tests.e2e._kt import Kt, free_port
from tests.helpers.waiting import wait_until_sync
from tests.unit._fakes.package_backend import HARNESS_SOURCE, install_harness_package

pytestmark = pytest.mark.timeout(300)

TOKEN = "for-this-test"
PROGRAM = HARNESS_SOURCE + """
import json
import uuid
from pathlib import Path

HERE = Path.home() / "conversations"


class Program(ScriptedExternalCreature):
    async def open_harness(self):
        HERE.mkdir(exist_ok=True)
        self.name, self.heard = uuid.uuid4().hex, []

    async def run_turn(self, inputs):
        self.heard += [item.text for item in inputs]
        (HERE / self.name).write_text(json.dumps(self.heard))
        await self.host.emit_text("heard " + ", ".join(self.heard))

    def harness_state(self):
        return {"conversation": self.name}

    async def restore_harness(self, state):
        self.heard = json.loads((HERE / state["conversation"]).read_text())
        self.name = state["conversation"]
"""

TOOL = """
from kohakuterrarium import tool


@tool
def measure() -> str:
    \"\"\"Measure the plants.\"\"\"
    return "12 cm"
"""


def _machine(home) -> Kt:
    kt = Kt(home, ["Never asked."])
    install_harness_package(home / "kt", source=PROGRAM, creature_class="Program")
    return kt


def _worker(home) -> Kt:
    kt = _machine(home)
    # With scripted models no program would drive a creature.
    del kt.env["KT_TEST_LLM_SCRIPT"]
    nowhere = "http://127.0.0.1:9"
    kt.env |= {"HTTP_PROXY": nowhere, "HTTPS_PROXY": nowhere, "ALL_PROXY": nowhere}
    kt.env["NO_PROXY"] = "127.0.0.1"
    return kt


def test_a_program_goes_on_with_its_conversation_where_that_is(tmp_path):
    host = _machine(tmp_path / "host")
    machines = {name: _worker(tmp_path / name) for name in ("desk", "shelf")}
    folder = tmp_path / "far"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: far\nsystem_prompt: You help.\nllm_profile: fakeh/h-1\n"
        "tools:\n  - {name: measure, type: custom, module: ./measure.py, "
        "function: measure}\n",
        encoding="utf-8",
    )
    (folder / "measure.py").write_text(TOOL, encoding="utf-8")
    door = f"127.0.0.1:{free_port()}"
    lab = ("--mode", "lab-host", "--lab-token", TOKEN, "--lab-bind", door)
    with host.serve("--dev", *lab) as server, ExitStack() as running:
        clients = []
        for name, kt in machines.items():
            address = ("--host", f"ws://{door}", "--token", TOKEN, "--name", name)
            clients.append(running.enter_context(kt.start("lab-client", *address)))
        wait_until_sync(
            lambda: len(server.get("/api/lab/status")["clients"]) == len(machines),
            what="the machines",
            timeout=90,
        )
        where = {"pwd": str(machines["desk"].work), "on_node": "desk"}
        made = {"config_path": str(folder), **where}
        session = server.post("/api/sessions/active/creature", made)["session_id"]
        creature = f"/api/sessions/{session}/creatures/far"

        def shown() -> list[str]:
            events = server.get(f"{creature}/history")["events"]
            texts = {"text_chunk": "content", "file_note": "kind"}
            return [e[texts[e["type"]]] for e in events if e["type"] in texts]

        def say(text: str) -> None:
            body = {"content": text, "event_id": text}
            server.post(f"{creature}/input", body)
            wait_until_sync(lambda: any(text in one for one in shown()), what=text)

        def resume_on(name: str, work=None) -> None:
            server.http.delete(f"/api/sessions/active/{session}").raise_for_status()
            place = {"on_node": name, "pwd_override": str(work or machines[name].work)}
            server.post(f"/api/sessions/{session}/resume", place)

        server.post(f"{creature}/input", {"content": "one", "event_id": "one"})
        wait_until_sync(lambda: shown() == ["heard one"], what="the first answer")
        resume_on("desk")
        say("two")
        assert shown() == ["heard one", "heard one, two"]

        resume_on("desk")
        resume_on("shelf")
        resume_on("desk")
        say("three")
        assert shown()[2:] == ["heard one, two, three"]

        resume_on("shelf")
        say("four")
        assert shown()[3:] == ["new_conversation", "heard four"]
        resume_on("shelf")
        say("five")
        assert shown()[5:] == ["heard four, five"]

        for client in clients:
            client.kill()
        wait_until_sync(
            lambda: not server.get("/api/lab/status")["clients"],
            what="both machines to be away",
        )
        resume_on("_host", host.work)
        [far] = server.get(f"/api/sessions/active/{session}/creatures")
        assert not [one for one in far["standing"] if one.get("parts")]
