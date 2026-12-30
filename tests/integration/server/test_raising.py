"""A creature is raised in Studio: from a sentence, by hand, and from a session.

The model is played by its prompt: the creature says what its system prompt tells it
and how many messages it has read, the keeper does what a test wrote down for it.
"""

import asyncio
import errno
import json
import re
import time
from collections.abc import AsyncIterator, Callable
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import pytest
import yaml
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.routes.catalog import _deps as catalog_deps
from kohakuterrarium.cli.session_file import resolve_session
from kohakuterrarium.session.store.lifecycle.alone import is_open_to_write
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.raising import record
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.terminal.ktui.start.sessions import saved_sessions
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.llm_seam import install_llm_seam
from kohakuterrarium.utils.file.atomic import write_json
from tests.helpers.system.links import link_folder

BREW = """\
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult


class Brew(BaseTool):
    tool_name = "brew"
    description = "Say how long a tea brews."

    async def _execute(self, args, **kwargs):
        return ToolResult(output=f"{args['tea']}: 4 minutes")
"""


STEEP = """\
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.tool.base import ToolResult


class Steep(BasePlugin):
    name = "steep"

    def get_prompt_content(self, context):
        return "## Steeping\\n\\nEverything is steeped."

    async def post_tool_execute(self, result, **kwargs):
        if kwargs["tool_name"] == "brew" and result.success:
            return ToolResult(output=f"{result.output}, steeped")
"""

POUR = """\
---
name: pour
description: How to pour tea.
---

Pour slowly.
"""


SHOP = """\
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult


class Shop(BaseTool):
    tool_name = "shop"
    description = "Look into the tea shop."

    def __init__(self, account="", code="", of=""):
        super().__init__()
        self._login = account, code

    async def _execute(self, args, **kwargs):
        if not all(self._login):
            return ToolResult(error="There is no login.")
        return ToolResult(output=f"signed in with {len(self._login[1])} letters")
"""


class _Model(ScriptedLLM):
    """Both creatures of Studio, told apart by their system prompts."""

    keeper: list[ScriptEntry] = []
    read_by_keeper: list[str] = []
    trial: list[ScriptEntry] = []
    # What stood last before every answer of a creature that is not the keeper.
    told: list[str] = []
    read_by_trial: list[str] = []
    # The creature of the trial does not answer while this is there.
    held: Path | None = None

    async def chat(self, messages: Any, **kwargs: Any) -> AsyncIterator[str]:
        keeper = str(self._normalize_messages(messages)[0]["content"]).startswith(
            "# Keeper"
        )
        while not keeper and self.held is not None and self.held.exists():
            await asyncio.sleep(0.01)
        async for part in super().chat(messages, **kwargs):
            yield part

    def _find_entry(self, messages: list[dict[str, Any]]) -> ScriptEntry:
        system = str(messages[0]["content"])
        if system.startswith("# Keeper"):
            self.read_by_keeper.append(json.dumps(messages, ensure_ascii=False))
            entry = self.keeper.pop(0) if self.keeper else ScriptEntry("Done.")
        else:
            self.read_by_trial.append(json.dumps(messages, ensure_ascii=False))
            said = [m for m in messages if m["role"] == "user"]
            self.told.append(str(said[-1]["content"]) if said else "")
            entry = ScriptEntry(f"{system.splitlines()[0]} ({len(said)})")
            entry = self.trial.pop(0) if self.trial else entry
        self.script = [entry, ScriptEntry(calls=[("none", {})])]
        return entry


class _Studio:
    """What the page does."""

    def __init__(self, client: TestClient, root: Path) -> None:
        self.client = client
        self.root = root
        self.name = ""
        self.service: Any = None
        self.kept = root.parent.parent / "data" / "sessions"

    def ask(self, method: str, url: str, /, status: int = 200, **body: Any) -> Any:
        answer = self.client.request(method, f"/api{url}", json=body or None)
        assert answer.status_code == status, answer.text
        return answer.json()

    def raising(self, step: str = "", status: int = 200, **body: Any) -> dict[str, Any]:
        """Ask about the creature, and follow it to the name it was given."""
        path = f"/studio/raise/creatures/{self.name}{step}"
        found = self.ask("POST" if step else "GET", path, status, **body)
        if "moved_to" not in found:
            return found
        self.name = found["moved_to"]
        return self.raising(step, **body)

    def folder(self) -> Path:
        return self.root / "creatures" / self.name

    def save(self, prompt: str, **config: Any) -> None:
        path = f"/studio/creatures/{self.name}"
        self.ask("PUT", path, config=config, prompts={"prompts/system.md": prompt})

    def say(self, kind: str, text: str) -> str:
        """Open the conversation, send ``text``, and wait for the answer."""
        found = self.raising("/open", kind=kind)[kind]
        base = f"/sessions/{found['session_id']}/creatures/{found['creature_id']}"
        self.ask("POST", f"{base}/chat", message=text)
        self.until(lambda: not self.raising()[kind]["busy"])
        return self.said(kind)[-1]

    def say_and_be_asked(self, kind: str, text: str) -> None:
        """Send ``text``, wait until the creature asks the user, and end it there."""
        found = self.raising("/open", kind=kind)[kind]
        at = f"/ws/sessions/{found['session_id']}/creatures/{found['creature_id']}/chat"
        with self.client.websocket_connect(at) as ws:
            ws.send_json({"type": "input", "content": text})
            self.until(lambda: self.raising()[kind]["asks"])
            assert self.ask("GET", "/studio/raise/creatures") == {self.name: "asks"}
        self.raising("/start-over", kind=kind)

    def said(self, kind: str) -> list[str]:
        return _answers(self, self.raising()[kind])

    def asked_by(self, kind: str) -> dict[str, str]:
        """Who sent each message there: "" for the user."""
        found = self.raising()[kind]
        base = f"/sessions/{found['session_id']}/creatures/{found['creature_id']}"
        events = self.ask("GET", f"{base}/history")["events"]
        said = [event for event in events if event.get("type") == "user_message"]
        return {one["content"]: one.get("way", "") for one in said}

    def until(self, done: Callable[[], bool]) -> None:
        end = time.monotonic() + 20
        while not done():
            assert time.monotonic() < end
            time.sleep(0.02)


def _answers(studio: "_Studio", side: dict[str, Any]) -> list[str]:
    base = f"/sessions/{side['session_id']}/creatures/{side['creature_id']}"
    events = studio.ask("GET", f"{base}/history")["events"]
    told = (e["message"] for e in events if e.get("type") == "assistant_message")
    return [message["content"] for message in told if message.get("content")]


@pytest.fixture
def studio(tmp_path, monkeypatch):
    install_llm_seam(monkeypatch, lambda: _Model())
    monkeypatch.setattr(_Model, "keeper", [])
    monkeypatch.setattr(_Model, "read_by_keeper", [])
    monkeypatch.setattr(_Model, "trial", [])
    monkeypatch.setattr(_Model, "told", [])
    monkeypatch.setattr(_Model, "read_by_trial", [])
    monkeypatch.setattr(_Model, "held", tmp_path / "held")
    approvals.choose(False)
    # The folder of an Android app has two names: ``/data/user/0`` leads to ``/data/data``.
    (tmp_path / "data").mkdir()
    link_folder(tmp_path / "user", tmp_path / "data")
    sessions = str(tmp_path / "user" / "sessions")
    root = tmp_path / "user" / "workspace"
    root.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", sessions)
    engine = Terrarium(session_dir=sessions)
    service = LocalTerrariumService(engine)
    set_service(service)
    try:
        with TestClient(create_app()) as client:
            page = _Studio(client, root)
            page.service = service
            page.ask("POST", "/studio/workspace/open", path=str(root))
            yield page
    finally:
        catalog_deps.set_workspace(None)
        set_service(None)


def test_a_change_acts_in_the_running_trial(studio):
    studio.name = studio.ask("POST", "/studio/raise/creatures", status=201)["name"]
    studio.save("You are a cat.")
    assert studio.say("trial", "Hello") == "You are a cat. (1)"

    # By the page, then with an editor from outside: the conversation goes on.
    studio.save("You are a dog.")
    assert studio.raising()["trial"]["current"]
    assert studio.say("trial", "And now?") == "You are a dog. (2)"
    prompt = studio.folder() / "prompts" / "system.md"
    prompt.write_text("You are a fish.", encoding="utf-8")
    assert studio.say("trial", "And now?") == "You are a fish. (3)"

    # A page that is connected is let go, so that it speaks to what was loaded.
    found = studio.raising()["trial"]
    sid, cid = found["session_id"], found["creature_id"]
    with studio.client.websocket_connect(
        f"/ws/sessions/{sid}/creatures/{cid}/chat"
    ) as ws:
        prompt.write_text("You are a frog.", encoding="utf-8")
        assert studio.raising()["trial"]["session_id"] == sid
        with pytest.raises(WebSocketDisconnect):
            while True:
                ws.receive_json()
    prompt.write_text("You are a fish.", encoding="utf-8")

    # It goes on in another folder, also in the next conversation.
    pond = studio.root / "pond"
    pond.mkdir()
    assert studio.raising()["trial"]["apart"]
    there = studio.raising("/works-in", folder=str(pond))["trial"]
    assert not there["apart"] and pond.samefile(there["works_in"])

    # A config KT cannot read is told, and the last good one goes on.
    config = studio.folder() / "config.yaml"
    good = config.read_text(encoding="utf-8")
    config.write_text("name: [", encoding="utf-8")
    broken = studio.raising()["trial"]
    assert broken["fault"] and not broken["current"]
    assert studio.say("trial", "Still there?") == "You are a fish. (4)"
    config.write_text(good + "\n# mended\n", encoding="utf-8")
    assert studio.raising()["trial"] | {"fault": "", "current": True} == (
        studio.raising()["trial"]
    )

    # Its conversations are its own: no open session of
    # the user, and no work in a project.
    rows = studio.ask("GET", "/sessions/open")
    assert rows and all(row["kept_by"]["kind"] == "studio" for row in rows)
    listed = studio.ask("GET", "/sessions?refresh=true&studio=true")["sessions"]
    assert {row["kept_by"]["kind"] for row in listed} == {"studio"}
    folder = str(studio.folder().resolve())
    raised = {"creature": studio.name, "folder": folder, "part": "trial"}
    assert [row["studio"] for row in listed] == [{**raised, "team": False, "now": True}]
    counted = studio.ask("GET", "/projects")
    assert not counted["projects"] and not counted["unassigned"]["session_count"]
    assert studio.ask("GET", "/sessions/stats")["count"] == 0
    # A search finds it only for who asks for those of Studio.
    for more, count in (("", 0), ("&studio=true", 1)):
        found = studio.ask("GET", f"/sessions?search=Hello&read=true{more}")
        assert (found["total"], found["hidden"]) == (count, 1 - count)
    # No terminal offers it, not even as the last one.
    assert not saved_sessions() and resolve_session(None, last=True) is None

    # Unloaded meanwhile, it comes back with what its files say then.
    sid = studio.raising()["trial"]["session_id"]
    studio.ask("DELETE", f"/sessions/active/{sid}")
    assert not studio.raising()["trial"]["session_id"]
    studio.save("You are a bird.")
    assert studio.say("trial", "Hello again") == "You are a bird. (5)"

    # A Gems that looks into it loads it at the same moment: the page gets that one.
    studio.ask("DELETE", f"/sessions/active/{sid}")
    saved = next(studio.kept.glob("*.kohakutr*-v4"), None)
    saved = saved or next(studio.kept.glob("*.kohakutr"))
    loads = studio.client.portal.start_task_soon(resume_session, studio.service, saved)
    studio.until(lambda: is_open_to_write(saved) or loads.done())
    assert studio.say("trial", "Still you?") == "You are a bird. (6)"
    assert loads.result().session_id == studio.raising()["trial"]["session_id"]

    # What cannot be loaded leaves nothing open, and goes on once it can.
    sid = studio.raising()["trial"]["session_id"]
    studio.ask("DELETE", f"/sessions/active/{sid}")
    good = studio.folder() / "config.yaml"
    kept = good.read_text(encoding="utf-8")
    good.write_text("name: [", encoding="utf-8")
    studio.raising("/open", status=400, kind="trial")
    good.write_text(kept, encoding="utf-8")
    assert studio.say("trial", "And now?") == "You are a bird. (7)"

    # It is started over while it is loaded, too.
    sid = studio.raising()["trial"]["session_id"]
    studio.ask("DELETE", f"/sessions/active/{sid}")
    loads = studio.client.portal.start_task_soon(resume_session, studio.service, saved)
    studio.until(lambda: is_open_to_write(saved) or loads.done())
    studio.raising("/start-over", kind="trial")
    assert not studio.raising()["trial"]["exists"]
    assert not is_open_to_write(saved)
    assert studio.say("trial", "Hello") == "You are a bird. (1)"
    assert pond.samefile(studio.raising()["trial"]["works_in"])
    listed = studio.ask("GET", "/sessions?refresh=true&studio=true")["sessions"]
    assert sorted(row["studio"]["now"] for row in listed) == [False, True]
    assert {row["studio"]["creature"] for row in listed} == {studio.name}

    # Deleted, it leaves its conversation to History.
    sid = studio.raising()["trial"]["session_id"]
    studio.ask("DELETE", f"/studio/creatures/{studio.name}?confirm=true")
    assert sid not in [row["session_id"] for row in studio.ask("GET", "/sessions/open")]
    left = studio.ask("GET", "/sessions?hidden=false&refresh=true")
    assert (left["sessions"], left["hidden"]) == ([], 2)


def test_a_creature_under_a_name_that_is_free_again_is_a_new_one(studio):
    made = [studio.ask("POST", "/studio/raise/creatures", status=201)["name"]]
    path = f"/studio/raise/creatures/{made[0]}"
    studio.ask("POST", f"{path}/name", name="tea-friend")
    # Who still looks for the old name is sent on, until another one has it.
    assert studio.ask("GET", path) == {"moved_to": "tea-friend"}
    made.append(studio.ask("POST", "/studio/raise/creatures", status=201)["name"])
    assert made[0] == made[1]
    assert not studio.ask("GET", path)["keeper"]["exists"]
    studio.ask("POST", f"{path}/name", name="mail-friend")
    names = {one.name for one in (studio.root / "creatures").iterdir()}
    assert names == {"tea-friend", "mail-friend"}


def test_the_folder_the_user_picks_is_where_it_is_tried(studio):
    """The keeper asks once; the creature is told of the new folder and no fault of its own."""
    studio.name = studio.ask("POST", "/studio/raise/creatures", status=201)["name"]
    config = {"name": "n", "system_prompt_file": "prompts/system.md"}
    studio.save("You read notes.", **config, tools=[{"name": "read"}])
    assert studio.say("trial", "Read them") == "You read notes. (1)"
    notes = studio.root.parent / "my notes"
    notes.mkdir()
    question = {"title": "Which folder has your notes?", "folder": True, "wait": True}
    # The other choice is to pick one.
    question["options"] = [{"name": "Made-up examples first"}]
    _Model.keeper += [
        ScriptEntry(calls=[("ask", question)]),
        ScriptEntry(calls=[("work_in", {"folder": str(notes)})]),
        ScriptEntry(calls=[("try_creature", {"message": "And now?"})]),
        ScriptEntry("It reads your notes."),
    ]
    found = studio.raising("/open", kind="keeper")["keeper"]
    at = f"/ws/sessions/{found['session_id']}/creatures/{found['creature_id']}/chat"
    with studio.client.websocket_connect(at) as ws:
        ws.send_json({"type": "input", "content": "Sum up my notes"})
        while (asked := ws.receive_json()).get("type") != "widget":
            pass
        # By this the page offers to pick one.
        assert asked["payload"]["spec"]["folder"] is True
        reply = {
            "type": "ui_reply",
            "event_id": asked["event_id"],
            "action_id": "submit",
        }
        ws.send_json({**reply, "values": {"text": str(notes)}})
        studio.until(lambda: studio.said("keeper")[-1:] == ["It reads your notes."])
    there = studio.raising()["trial"]
    assert not there["apart"] and notes.samefile(there["works_in"])
    assert notes.as_posix() not in _Model.read_by_trial[0]
    assert "right for the folder of that time" in _Model.read_by_trial[1]


def test_a_conversation_is_started_over_whether_or_not_it_is_loaded(
    studio, monkeypatch
):
    """It is not after a restart of KT, or when nobody looked at the page for a while."""
    studio.name = studio.ask("POST", "/studio/raise/creatures", status=201)["name"]
    for kind in ("trial", "keeper"):
        studio.say(kind, "Hello")
        found = studio.raising()[kind]["session_id"]
        studio.ask("DELETE", f"/sessions/active/{found}")
        assert studio.raising()[kind]["session_id"] == ""
        assert studio.raising()[kind]["exists"]
        studio.raising("/start-over", kind=kind)
        assert not studio.raising()[kind]["exists"]
    # What was said while raising it is no work of the user in the History of KT.
    seen = studio.ask("GET", "/sessions?hidden=false&refresh=true")
    assert (seen["sessions"], seen["hidden"]) == ([], 2)
    assert not studio.ask("GET", "/sessions")["sessions"]
    assert studio.ask("GET", "/sessions?studio=true")["total"] == 2

    # One that was loaded again, and goes by another name now, is started over as well.
    for kind in ("trial", "keeper"):
        studio.say(kind, "Hello")
    studio.raising("/name", name="heron")
    for kind in ("trial", "keeper"):
        if found := studio.raising()[kind]["session_id"]:
            studio.ask("DELETE", f"/sessions/active/{found}")
        assert studio.raising("/open", kind=kind)[kind]["session_id"]
        assert not studio.raising("/start-over", kind=kind)[kind]["exists"]

    # The disk is full when a new one is noted: it ends, and the next press starts one.
    def is_full(path: Path, data: Any, **more: Any) -> None:
        if any(row.get("trial") for row in data["creatures"]):
            raise OSError(errno.ENOSPC, "No space left on device")
        write_json(path, data, **more)

    with monkeypatch.context() as patch:
        patch.setattr(record, "write_json", is_full)
        studio.raising("/open", 507, kind="trial")
    assert studio.service.engine.list_creatures() == []
    assert studio.raising("/open", kind="trial")["trial"]["session_id"]


def test_studio_tells_what_a_creature_reads_did_and_cost(studio):
    """The facts beside a creature; none of them is said to its model."""
    studio.name = studio.ask("POST", "/studio/raise/creatures", status=201)["name"]
    path = f"/studio/raise/creatures/{studio.name}"
    for place, text in {
        "tools/brew.py": BREW,
        "tools/steep.py": STEEP,
        "prompts/skills/pour/SKILL.md": POUR,
    }.items():
        (studio.folder() / place).parent.mkdir(parents=True, exist_ok=True)
        (studio.folder() / place).write_text(text, encoding="utf-8")
    brew = {"name": "brew", "type": "custom", "module": "./tools/brew.py"}
    steep = {"name": "steep", "type": "custom", "module": "./tools/steep.py"}
    config = {
        "tools": [brew | {"class": "Brew"}, "write"],
        "plugins": [steep | {"class": "Steep"}],
    }
    studio.save("You sell tea.", **config)

    # Before a trial there is nothing to weigh, and the shelf says what a tool will take.
    assert studio.ask("GET", f"{path}/sizes")["loaded"] is False
    assert studio.ask("GET", f"{path}/trials")["trials"] == []
    shelf = studio.ask("GET", "/studio/catalog/sizes")
    (pour,) = [
        one for one in studio.ask("GET", f"{path}/skills") if one["name"] == "pour"
    ]
    assert (pour["origin"], pour["body"].strip()) == ("creature", "Pour slowly.")

    _Model.trial.append(
        ScriptEntry("Green tea.", usage={"prompt_tokens": 900, "completion_tokens": 9})
    )
    studio.say("trial", "Which tea?")
    weighed = studio.ask("GET", f"{path}/sizes")
    parts = {(one["kind"], one["name"]): one for one in weighed["parts"]}
    assert weighed["tokens"] == sum(one["tokens"] for one in parts.values())
    assert parts["tool", "brew"]["origin"]["kind"] == "custom"
    assert shelf["tools"]["write"] >= parts["tool", "write"]["tokens"] > 0
    assert parts["prompt", ""]["tokens"] > 0
    (steep,) = [one for one in weighed["plugins"] if one["name"] == "steep"]
    assert steep["tokens"] == parts["plugin", "steep"]["tokens"] > 0
    assert (steep["hooks"], steep["brings"]) == (["post_tool_execute"], ["prompt"])

    # What a tool says of itself, and what it takes.
    write = studio.ask("GET", f"{path}/tools/write")
    assert write["description"] and not write["fault"]
    assert {"path", "content"} <= {one["name"] for one in write["params"]}
    assert studio.ask("GET", f"{path}/tools/kettle")["params"] == []

    # A tool is called as the creature would, with its plugins and in its folder.
    tried = studio.ask("POST", f"{path}/tools/brew/try", args={"tea": "oolong"})
    assert (tried["ok"], tried["output"]) == (True, "oolong: 4 minutes, steeped")
    leaf = {"path": "leaf.txt", "content": "green"}
    assert studio.ask("POST", f"{path}/tools/write/try", args=leaf)["ok"]
    works_in = Path(studio.raising()["trial"]["works_in"])
    assert (works_in / "leaf.txt").read_text("utf-8") == "green"
    assert not studio.ask("POST", f"{path}/tools/brew/try", args={})["ok"]
    studio.ask("POST", f"{path}/tools/kettle/try", 400, args={})
    studio.say("trial", "And now?")
    assert "oolong" not in _Model.read_by_trial[-1]

    # Every conversation with it, also an ended one, and what all of them took.
    studio.raising("/start-over", kind="trial")
    studio.say("trial", "Hello")
    studio.say("keeper", "Hello")
    told = studio.ask("GET", f"{path}/trials?count=1")
    assert (told["total"], len(told["trials"]), told["unread"]) == (2, 1, 0)
    newest, older = studio.ask("GET", f"{path}/trials")["trials"]
    assert (newest["now"], older["now"]) == (True, False)
    said = [(one["user"], one["reply"]) for one in older["exchanges"]]
    assert said[0] == ("Which tea?", "Green tea.") and len(said) == 2
    assert older["tokens_in"] >= 900
    assert told["used"]["trial"]["tokens_in"] == sum(
        one["tokens_in"] for one in (newest, older)
    )

    # The same question with a plugin and without it.
    compared = studio.ask("POST", f"{path}/compare", without="steep")["compared"]
    read = len(_Model.read_by_trial)
    studio.ask("POST", f"{path}/compare/say", messages=["Which tea?"])
    studio.until(lambda: all(_answers(studio, one) for one in compared["sides"]))
    steeped = ["Everything is steeped." in one for one in _Model.read_by_trial[read:]]
    assert sorted(steeped) == [False, True]
    studio.ask("DELETE", f"{path}/compare")

    # The keeper hears what the page has open, and a look in the config is its picture.
    studio.ask("POST", f"{path}/shown", what="the tool brew")
    studio.say("keeper", "Make this one shorter")
    assert "the tool brew" in _Model.read_by_keeper[-1]
    studio.save("You sell tea.", **config, look="onyx")
    assert studio.raising()["looks"][""] == "onyx"


def test_a_creature_has_one_face_in_studio_and_in_its_sessions(studio):
    studio.name = studio.ask("POST", "/studio/raise/creatures", status=201)["name"]
    face = studio.raising()["looks"][""]

    def worn(session: str) -> str:
        [one] = studio.ask("GET", f"/sessions/active/{session}")["creatures"]
        return one["look"]

    def begin() -> str:
        where = {"config_path": str(studio.folder()), "pwd": str(studio.root)}
        begun = studio.ask("POST", "/sessions/active/creature", **where)
        return begun["session_id"]

    # Its trial has it, also when that takes changed files or was not loaded for a while.
    for prompt in ("You sell tea.", "You sell coffee."):
        studio.save(prompt)
        studio.say("trial", "Hello")
        trial = studio.raising()["trial"]["session_id"]
        assert worn(trial) == studio.raising()["looks"][""] == face
        studio.ask("DELETE", f"/sessions/active/{trial}")
        assert studio.raising()["looks"][""] == face

    assert studio.ask("GET", "/studio/raise/faces") == {studio.name: face}

    # Every session has it; one that is picked there is that of the creature everywhere.
    first, second = begin(), begin()
    assert (worn(first), worn(second)) == (face, face)
    another = "onyx" if face != "onyx" else "jade"
    [one] = studio.ask("GET", f"/sessions/active/{second}")["creatures"]
    at = f"/sessions/active/{second}/creatures/{one['creature_id']}/look"
    studio.ask("POST", at, look=another)
    assert (worn(first), worn(second)) == (another, another)
    assert studio.raising()["looks"][""] == another
    assert studio.ask("GET", "/studio/raise/faces") == {studio.name: another}

    # So is one that is picked in Studio, also for the sessions that run.
    studio.raising("/open", kind="trial")
    studio.save("You sell tea.", look="shell")
    assert studio.raising()["looks"][""] == "shell"
    assert worn(studio.raising()["trial"]["session_id"]) == "shell"
    assert (worn(begin()), worn(first)) == ("shell", "shell")


def test_a_copy_and_what_is_given_away_have_the_face_of_the_creature(studio, tmp_path):
    """Its face was given at random, so no file of it names one."""
    studio.name = studio.ask("POST", "/studio/raise/creatures", status=201)["name"]
    face = studio.raising()["looks"][""]
    creatures = "/studio/creatures"
    source = str(studio.folder())
    studio.ask("POST", creatures, status=201, name="twin", fork_from=source)
    away = studio.ask("POST", f"{creatures}/{studio.name}/copy", status=201)
    faces = studio.ask("GET", "/studio/raise/faces")
    assert faces == {studio.name: face, "twin": face}
    gift = studio.ask(
        "POST",
        "/studio/workspace/package",
        status=201,
        name="a-gift",
        folder=str(tmp_path / "gifts"),
        parts=[f"creatures/{studio.name}"],
    )
    given = Path(gift["root"]) / "creatures" / studio.name / "config.yaml"
    assert yaml.safe_load(given.read_text("utf-8"))["look"] == face
    studio.ask("POST", "/studio/workspace/open", path=away["root"])
    assert studio.ask("GET", "/studio/raise/faces") == {away["name"]: face}


def test_a_part_of_a_creature_is_read_changed_and_weighed_against_its_absence(studio):
    """What the page of one tool, plugin, sub-agent or skill does."""
    studio.name = studio.ask("POST", "/studio/raise/creatures", status=201)["name"]
    path = f"/studio/raise/creatures/{studio.name}"
    for place, text in {
        "tools/brew.py": BREW.replace("\n", "\r\n"),
        "tools/steep.py": STEEP,
        "prompts/skills/pour/SKILL.md": POUR,
    }.items():
        (studio.folder() / place).parent.mkdir(parents=True, exist_ok=True)
        (studio.folder() / place).write_bytes(text.encode())
    brew = {"name": "brew", "type": "custom", "module": "./tools/brew.py"}
    steep = {"name": "steep", "type": "custom", "module": "./tools/steep.py"}
    config = {
        "tools": [brew | {"class": "Brew"}, "write"],
        "plugins": [steep | {"class": "Steep"}],
        "subagents": ["explore"],
    }
    studio.save("You sell tea.", **config)

    def part(which: str, status: int = 200, **change: Any) -> dict[str, Any]:
        method = "PUT" if change else "GET"
        return studio.ask(method, f"{path}/parts/{which}", status, **change)

    # Each says where it is from and who has it, also what is not of this workspace.
    own = part("tool/brew")
    assert (own["origin"]["kind"], own["own"]) == ("creature", True)
    assert own["users"] == [studio.name]
    assert part("tool/write")["origin"]["kind"] == "builtin"
    assert "path" in [one["name"] for one in part("tool/write")["gets"]]
    assert part("subagent/explore")["prompt"].startswith("# explore")
    plugin = part("plugin/steep")
    assert (plugin["hooks"], plugin["brings"]) == (["post_tool_execute"], ["prompt"])
    assert part("skill/pour")["body"].strip() == "Pour slowly."
    part("tool/kettle", 404)

    # Changed by hand: the rest of the file and its line ends stay, the trial has it.
    source = own["module"]["raw_source"].replace("4 minutes", "5 minutes")
    part("tool/brew", source=source)
    assert part("tool/brew", form={"description": "Time a tea."})["description"] == (
        "Time a tea."
    )
    written = (studio.folder() / "tools/brew.py").read_bytes()
    assert b"5 minutes" in written
    assert written.count(b"\n") == written.count(b"\r\n")
    tried = studio.ask("POST", f"{path}/tools/brew/try", args={"tea": "oolong"})
    assert tried["output"] == "oolong: 5 minutes, steeped"
    # Code that Python cannot read is told with its line, as is one that fails in a call.
    part("tool/brew", source=source.replace("class Brew", "clas Brew"))
    tried = studio.ask("POST", f"{path}/tools/brew/try", args={"tea": "oolong"})
    line = source.splitlines()[tried["line"] - 1]
    assert (tried["ok"], line.startswith("class Brew")) == (False, True), tried
    part("tool/brew", source=source)
    part("skill/pour", body="Pour fast.")
    skill = (studio.folder() / "prompts/skills/pour/SKILL.md").read_text("utf-8")
    assert "description: How to pour tea." in skill and "Pour fast." in skill
    part("tool/write", 400, source="broken")

    # The same creature without the plugin and with it.
    compared = studio.ask("POST", f"{path}/compare", without="steep")["compared"]
    assert compared["without"] == "steep"
    studio.ask("POST", f"{path}/compare/say", messages=["Which tea?"])
    studio.until(lambda: all(_answers(studio, side) for side in compared["sides"]))
    prompts = [json.loads(one)[0]["content"] for one in _Model.read_by_trial[-2:]]
    assert sorted("Everything is steeped." in one for one in prompts) == [False, True]


def test_a_creature_gets_what_only_its_user_has(studio):
    """A login goes from the page to the tool, and neither into a session nor to a model."""
    studio.name = studio.ask("POST", "/studio/raise/creatures", status=201)["name"]
    config = yaml.safe_load((studio.folder() / "config.yaml").read_text("utf-8"))
    options = {"account": "${TEA_ACCOUNT}", "code": "${TEA_CODE}", "of": "${TEA_OF:x}"}
    tool = {"name": "shop", "type": "custom", "module": "./tools/shop.py"}
    config["tools"] = [tool | {"class": "Shop", "options": options}]
    (studio.folder() / "tools").mkdir(exist_ok=True)
    (studio.folder() / "tools" / "shop.py").write_text(SHOP, encoding="utf-8")
    studio.save("You sell tea.", **config)
    _Model.keeper += [
        ScriptEntry(calls=[("look_at_creature", {}), ("try_tool", {"tool": "shop"})]),
        ScriptEntry("I need your login."),
    ]
    studio.say("keeper", "Sell tea")
    assert "TEA_ACCOUNT (not given yet), TEA_CODE (not given yet)" in str(
        _Model.read_by_keeper
    )
    trial = studio.raising("/open", kind="trial")
    given = {"TEA_ACCOUNT": "leaf@example.org", "TEA_CODE": "green-and-black"}
    assert [(one["name"], one["given"]) for one in trial["needs"]] == [
        (name, "") for name in given
    ]
    after = studio.raising("/values", values=given)
    assert [one["given"] for one in after["needs"]] == ["kt", "kt"]
    # The trial has it at once, in the same conversation.
    assert after["trial"]["session_id"] == trial["trial"]["session_id"]
    assert after["trial"]["revision"] != trial["trial"]["revision"]
    _Model.keeper += [
        ScriptEntry(calls=[("try_tool", {"tool": "shop"})]),
        ScriptEntry("It is open."),
    ]
    studio.say("keeper", "Done")
    assert "signed in with 15 letters" in str(_Model.read_by_keeper)
    studio.say("trial", "Hello")
    kept = [
        one.read_bytes()
        for one in studio.kept.rglob("*.kohakutr*")
        if one.name.endswith((".kohakutr", "-wal"))
    ]
    assert kept and not any(
        value.encode() in one for one in kept for value in given.values()
    )
    forgotten = studio.raising("/values", values={"TEA_CODE": ""})
    assert [one["given"] for one in forgotten["needs"]] == ["kt", ""]


def test_the_keeper_builds_a_creature(studio):
    begun = studio.ask("POST", "/studio/raise/creatures", status=201)["name"]
    studio.name = begun
    config = {
        "name": "x",
        "system_prompt_file": "prompts/system.md",
        "tools": [
            {
                "name": "brew",
                "type": "custom",
                "module": "./tools/brew.py",
                "class": "Brew",
            }
        ],
    }
    _Model.keeper += [
        ScriptEntry(calls=[("look_at_creature", {})]),
        ScriptEntry(
            calls=[("name_creature", {"name": "tea-friend", "description": "Tea."})]
        ),
        ScriptEntry(
            calls=[
                (
                    "write",
                    {
                        "path": f"{studio.root}/creatures/tea-friend/tools/brew.py",
                        "content": BREW,
                    },
                )
            ]
        ),
        ScriptEntry(
            calls=[("read", {"path": "creatures/tea-friend/config.yaml"})],
        ),
        ScriptEntry(
            calls=[
                (
                    "write",
                    {
                        "path": "creatures/tea-friend/config.yaml",
                        "content": yaml.safe_dump(config | {"name": "tea-friend"}),
                    },
                ),
                # Of the same answer: it finds what was just written.
                ("try_tool", {"tool": "brew", "args": {"tea": "oolong"}}),
            ]
        ),
        ScriptEntry(calls=[("try_creature", {"message": "How long for green?"})]),
        ScriptEntry("It knows how long a tea brews."),
    ]
    studio.say("keeper", "Something that helps me with tea")
    assert studio.name == "tea-friend"
    assert studio.said("keeper")[-1] == "It knows how long a tea brews."
    told = _Model.read_by_keeper[-1]
    assert "oolong: 4 minutes" in told
    assert "(1)" in told
    # The user sees what the keeper tried, and goes on with it.
    assert "(2)" in studio.say("trial", "And black?")
    asked = {"How long for green?": "keeper", "And black?": ""}
    assert studio.asked_by("trial") == asked
    assert studio.ask("GET", "/studio/raise/creatures") == {}

    # What it changed can be compared, under the new name, and is taken back.
    path = f"/studio/raise/creatures/{studio.name}"
    was = studio.ask("GET", f"{path}/before")
    assert studio.raising()["before"] == "", "it is the first there is"
    assert (was["config"]["name"], was["config"]["tools"]) == ("new-creature", [])
    assert was["files"] == {"tools/brew.py": {"before": None, "now": BREW}}
    made = studio.folder() / "tools" / "brew.py"
    by_keeper = made.read_bytes()
    made.write_text(BREW + "# mine\n", encoding="utf-8")
    studio.ask("POST", f"{path}/restore", files=["tools/brew.py"])
    assert made.exists(), "what the user wrote since stays"
    made.write_bytes(by_keeper)
    studio.ask("POST", f"{path}/restore", files=["tools/brew.py", "../x"])
    assert not made.exists()

    # The next request begins with the files as they are then.
    made.write_bytes(by_keeper)
    brew = "creatures/tea-friend/tools/brew.py"
    change = {"path": brew, "old": "4 minutes", "new": "5 minutes"}
    _Model.keeper += [
        ScriptEntry(calls=[("read", {"path": brew})]),
        ScriptEntry(calls=[("edit", change)]),
        ScriptEntry("It takes longer now."),
    ]
    studio.say("keeper", "A bit longer")
    assert "5 minutes" in made.read_text(encoding="utf-8")
    # A question changes nothing: what was changed last is still told, and what the
    # user wrote meanwhile is not taken for the keeper's.
    changed = studio.raising()["before"]
    mine = studio.folder() / "notes.md"
    mine.write_text("mine", encoding="utf-8")
    _Model.keeper.append(ScriptEntry("Green tea, at 80 degrees."))
    studio.say("keeper", "Which tea did you think of?")
    assert studio.raising()["before"] == changed != ""
    studio.ask("POST", f"{path}/restore", files=["notes.md"])
    assert mine.exists()
    mine.unlink()
    studio.ask("POST", f"{path}/restore", files=["tools/brew.py"])
    assert made.read_bytes() == by_keeper
    assert studio.raising()["before"] == ""

    # A file that nobody can read is mended, and is nothing to compare with.
    config = studio.folder() / "config.yaml"
    good = config.read_text(encoding="utf-8")
    config.write_text(good + "\nplugins: [\n", encoding="utf-8")
    write = {"path": "creatures/tea-friend/config.yaml", "content": good}
    _Model.keeper += [
        ScriptEntry(calls=[("read", {"path": write["path"]})]),
        ScriptEntry(calls=[("write", write)]),
        ScriptEntry("It works again."),
    ]
    studio.say("keeper", "Mend it")
    assert studio.raising()["trial"]["fault"] == studio.raising()["before"] == ""
    studio.raising("/start-over", kind="keeper")

    # While the creature answers the user, the keeper does not take it away.
    trial = studio.raising()["trial"]
    sid, cid = trial["session_id"], trial["creature_id"]
    again = {"message": "Hello", "fresh": True}
    _Model.keeper += [ScriptEntry(calls=[("try_creature", again)])]
    _Model.held.touch()
    with studio.client.websocket_connect(
        f"/ws/sessions/{sid}/creatures/{cid}/chat"
    ) as ws:
        ws.send_json({"type": "input", "content": "And white?"})
        studio.until(lambda: studio.raising()["trial"]["busy"])
        studio.say("keeper", "Try it from the start")
        _Model.held.unlink()
        studio.until(lambda: not studio.raising()["trial"]["busy"])
    assert "is answering the user" in _Model.read_by_keeper[-1]
    assert studio.raising()["trial"]["session_id"] == sid
    answer = studio.said("trial")[-1]
    assert "(3)" in answer

    # Told that something was wrong, it has read what the user tried, once.
    studio.say("keeper", "That was wrong")
    studio.say("keeper", "Still")
    assert _Model.read_by_keeper[-1].count(f"> And white?\\n{answer}") == 1
    assert "> How long for green?" not in _Model.read_by_keeper[-1]

    # The next one begins under the free name, with conversations of its own.
    again = studio.ask("POST", "/studio/raise/creatures", status=201)["name"]
    assert again == begun
    first = studio.raising()
    studio.name = again
    studio.say("keeper", "Something for coffee")
    studio.say("trial", "Hello")
    other = studio.raising()
    assert studio.name == again
    assert other["trial"]["works_in"] != first["trial"]["works_in"]
    assert other["keeper"]["session_id"] != first["keeper"]["session_id"]
    studio.name = "tea-friend"
    assert studio.raising()["trial"] == first["trial"]


def test_two_generations_answer_side_by_side_and_one_is_kept(studio):
    studio.name = studio.ask("POST", "/studio/raise/creatures", status=201)["name"]
    prompt = f"creatures/{studio.name}/prompts/system.md"
    path = f"/studio/raise/creatures/{studio.name}"
    elder = studio.root / "creatures" / "elder"
    elder.mkdir()
    (elder / "config.yaml").write_text("name: elder\ntools: []\n", encoding="utf-8")

    def built(text: str, **also: str) -> None:
        """The keeper writes the prompt anew because the user asked for ``text``."""
        calls = [("read", {"path": prompt}), ("write", {"path": prompt, **also})]
        _Model.keeper += [*(ScriptEntry(calls=[one]) for one in calls)]
        _Model.keeper.append(ScriptEntry("Done."))
        studio.say("keeper", text)

    assert studio.raising()["earlier"] is False
    built("A bird", content="You are a bird.\n")
    # An empty creature is nothing to compare with.
    assert studio.raising()["earlier"] is False
    config = {"base_config": "../elder", "description": "It sings."}
    studio.save("You are a bird.\n", **config)
    assert studio.say("trial", "Who are you?") == "You are a bird. (1)"
    works_in = Path(studio.raising()["trial"]["works_in"])
    (works_in / "notes.md").write_text("mine", encoding="utf-8")
    built("Rather a fish", content="You are a fish.\n")
    (studio.folder() / "extra.md").write_text("by hand", encoding="utf-8")

    found = studio.ask("GET", f"{path}/generations")
    assert found["said"] == ["Who are you?"]
    told = [(one["by"], one["why"], one["now"]) for one in found["generations"]]
    assert told == [
        ("keeper", "Rather a fish", False),
        ("hand", "", False),
        ("keeper", "A bird", False),
    ]
    bird = found["generations"][1]["id"]

    # What each made of the one before it, any two, and the present state.
    fish = f"{path}/generations/{found['generations'][0]['id']}/changes"
    own = "prompts/system.md"
    step = studio.ask("GET", fish)
    assert [step[side]["prompts"][own] for side in ("before", "now")] == [
        "You are a bird.\n",
        "You are a fish.\n",
    ]
    assert (step["before"]["id"], step["files"]) == (bird, {})
    first = found["generations"][2]["id"]
    wide = studio.ask("GET", f"{fish}?since={first}")
    assert "description" not in wide["before"]["config"]
    assert wide["now"]["config"]["description"] == "It sings."
    now = studio.ask("GET", f"{path}/generations/now/changes")
    assert now["files"] == {"extra.md": {"before": None, "now": "by hand"}}
    assert studio.ask("GET", f"{path}/generations/now/changes?since=now")["files"] == {}

    compared = studio.ask("POST", f"{path}/compare", left=bird)["compared"]
    assert compared["copied"] and compared["works_in"] == str(works_in)
    assert compared["sides"][0]["generation"] == bird
    # The list of open sessions says of each which generation speaks there.
    sides = {side["session_id"] for side in compared["sides"]}
    rows = studio.ask("GET", "/sessions/open")
    told = [one["generation"] for one in rows if one["runtime_id"] in sides]
    assert len(told) == 2
    assert [one["now"] for one in told if one["id"] == bird] == [False]
    assert [one["now"] for one in told if one["id"] != bird] == [True]
    studio.ask("POST", f"{path}/compare/say", messages=["Who are you?", "Sure?"])

    def said() -> list[list[str]]:
        return [_answers(studio, side) for side in compared["sides"]]

    studio.until(lambda: all(len(one) == 2 for one in said()))
    assert said() == [
        ["You are a bird. (1)", "You are a bird. (2)"],
        ["You are a fish. (1)", "You are a fish. (2)"],
    ]
    # Each has the files of the trial for itself, and the trial is not touched.
    for side in compared["sides"]:
        at = f"/sessions/{side['session_id']}/creatures/{side['creature_id']}"
        own = Path(studio.ask("GET", f"{at}/working-dir")["pwd"])
        assert own != works_in and (own / "notes.md").read_text("utf-8") == "mine"
    assert len(studio.said("trial")) == 1

    kept = studio.ask("POST", f"{path}/generations/{bird}")
    assert kept["compared"] is None and kept["trial"]["fault"] == ""
    assert not (studio.folder() / "extra.md").exists()
    assert studio.say("trial", "And now?").startswith("You are a bird.")
    # What it was is not lost, and the keeper is told once.
    rows = studio.ask("GET", f"{path}/generations")["generations"]
    assert [one["by"] for one in rows][:3] == ["back", "hand", "keeper"]
    assert rows[0]["now"] is True
    studio.say("keeper", "Go on")
    assert "went back to an earlier state" in _Model.read_by_keeper[-1]
    studio.say("keeper", "Go on")
    assert _Model.read_by_keeper[-1].count("went back to an earlier state") <= 1
    studio.ask("POST", f"{path}/generations/{rows[1]['id']}")
    assert (studio.folder() / "extra.md").read_text("utf-8") == "by hand"

    # Leaving the comparison changes nothing.
    studio.ask("POST", f"{path}/compare", left=bird)
    assert studio.ask("DELETE", f"{path}/compare")["compared"] is None
    assert (studio.folder() / "extra.md").exists()


def test_the_keeper_builds_one_that_descends_and_wakes_by_itself(studio):
    parent = studio.root / "creatures" / "watcher"
    parent.mkdir(parents=True)
    (parent / "config.yaml").write_text(
        "name: watcher\nsystem_prompt: You watch.\ntools: [read]\n", encoding="utf-8"
    )
    studio.name = studio.ask("POST", "/studio/raise/creatures", status=201)["name"]
    config = {
        "name": studio.name,
        "description": "Looks at the statements in its folder.",
        "base_config": "../watcher",
        "tools": ["glob"],
        "triggers": [
            {
                "type": "schedule",
                "options": {"daily_at": "09:00", "days": [5]},
                "prompt": "Look.",
            }
        ],
    }
    path = f"creatures/{studio.name}/config.yaml"
    _Model.keeper += [
        ScriptEntry(calls=[("read", {"path": path})]),
        ScriptEntry(
            calls=[("write", {"path": path, "content": yaml.safe_dump(config)})]
        ),
        ScriptEntry(calls=[("look_at_creature", {})]),
        ScriptEntry("It looks around every morning."),
    ]
    studio.say("keeper", "Like the watcher, but every morning")
    told = _Model.read_by_keeper[-1]
    assert "Triggers: schedule" in told
    # What it has from the one it descends from, and its own.
    tools = re.search(r"Tools: ([\w, -]+)", told).group(1).split(", ")
    assert {"read", "glob"} <= set(tools)
    assert studio.say("trial", "Hello").startswith("You watch.")

    # Before a session of it starts the user reads what it expects and when it wakes,
    # and in the session again.
    at = {"path": str(studio.folder())}
    url = f"/configs/creatures/before-start?{urlencode(at)}"
    told = studio.ask("GET", url)
    assert told["description"] == config["description"]
    assert datetime.fromtimestamp(told["wakes_at"]).strftime("%H:%M") == "09:00"
    assert 0 < told["wakes_at"] - time.time() <= 31 * 86400
    body = {"config_path": str(studio.folder()), "pwd": str(studio.root)}
    run = studio.ask("POST", "/sessions/active/agents", **body)
    place = f"/sessions/{run['session_id']}/creatures/{run['agent_id']}/triggers"
    [trigger] = studio.ask("GET", place)
    assert trigger["next_at"] == told["wakes_at"]


def test_the_clock_does_not_wake_a_trial_but_a_press_does(studio):
    """A trial that wakes by itself works in the user's folder while nobody looks."""
    studio.name = studio.ask("POST", "/studio/raise/creatures", status=201)["name"]
    prompt = "Look at the pond."
    ticking = {"interval": 0.05, "immediate": True}
    morning = {"type": "schedule", "options": {"daily_at": "08:00"}, "prompt": "Rise."}
    timer = {"type": "timer", "options": ticking, "prompt": prompt}
    visit = {"what": "tag", "which": "pond"}
    pond = {"type": "happening", "options": visit, "prompt": "Somebody is there."}
    wakers = [morning, timer, pond]
    studio.save("You watch.", name="heron", triggers=wakers)

    def due() -> dict[str, float]:
        return {one["id"]: one["at"] for one in studio.raising()["trial"]["wakes"]}

    # The times are told before there is a conversation, and stay the same in it.
    known = due()
    [daily] = [one for one in known if one.startswith("schedule")]
    [often] = [one for one in known if one.startswith("timer")]
    [touched] = [one for one in known if one.startswith("happening")]
    assert known[touched] is None
    assert datetime.fromtimestamp(known[daily]).strftime("%H:%M") == "08:00"
    assert studio.say("trial", "Hello") == "You watch. (1)"
    assert due()[daily] == known[daily]
    trial = studio.raising()["trial"]
    place = f"/sessions/{trial['session_id']}/creatures/{trial['creature_id']}"
    assert {one["next_at"] for one in studio.ask("GET", f"{place}/triggers")} == {None}

    # Changed files, and a conversation that was unloaded, leave the clock at rest.
    studio.save("You wait.", name="heron", triggers=wakers)
    assert studio.say("trial", "Still?").startswith("You wait. (")
    studio.ask("DELETE", f"/sessions/active/{trial['session_id']}")
    assert studio.say("trial", "And now?").startswith("You wait. (")
    # Nor does what happens on the phone of the user.
    seen = {"source": "phone", **visit, "at": time.time() - 100}
    assert studio.ask("POST", "/happenings", **seen) == {"status": "taken", "woken": []}
    assert _Model.told == ["Hello", "Still?", "And now?"]

    studio.raising("/wake", trigger=often)
    studio.until(lambda: len(_Model.told) == 4)
    by_hand = _Model.told[-1]
    studio.raising("/wake", trigger=daily)
    studio.until(
        lambda: len(_Model.told) == 5 and not studio.raising()["trial"]["busy"]
    )
    assert "Rise." in _Model.told[-1]
    studio.raising("/wake", trigger=touched)
    studio.until(
        lambda: len(_Model.told) == 6 and not studio.raising()["trial"]["busy"]
    )
    assert "Somebody is there." in _Model.told.pop()
    studio.raising("/wake", status=400, trigger="nobody")

    # A session of it is woken by the clock, with the words the press sent.
    body = {"config_path": str(studio.folder()), "pwd": str(studio.root)}
    run = studio.ask("POST", "/sessions/active/agents", **body)
    studio.until(lambda: len(_Model.told) > 5)
    assert _Model.told[5] == by_hand
    # It is woken by its tag, once for one touch however often the phone says so.
    told = {**seen, "which": "Pond", "at": time.time()}
    first = studio.ask("POST", "/happenings", **told)
    assert [one["place"] for one in first["woken"]] == [f"session/{run['session_id']}"]
    again = studio.ask("POST", "/happenings", **told)
    assert again == {**first, "status": "known"}
    studio.until(lambda: any("Somebody is there." in one for one in _Model.told))
    for other, status in (({"which": "desk"}, "taken"), ({"at": 1000}, "late")):
        answer = studio.ask("POST", "/happenings", **{**told, **other})
        assert answer == {"status": status, "woken": []}
    assert sum("Somebody is there." in one for one in _Model.told) == 1
    rows = studio.ask("GET", "/happenings")["happenings"]
    assert [one["which"] for one in rows] == ["desk", "Pond", "pond"]
    studio.ask("DELETE", f"/sessions/active/{run['session_id']}")

    # So is the conversation that was a trial, once the user goes on with it.
    saved = studio.ask("GET", "/sessions?refresh=true&studio=true")["sessions"]
    [ended] = [row["name"] for row in saved if row["studio"]]
    studio.raising("/start-over", kind="trial")
    before = len(_Model.told)
    studio.ask("POST", f"/sessions/{ended}/resume")
    studio.until(lambda: len(_Model.told) > before)


def test_a_session_becomes_a_creature_and_a_team(studio):
    folder = studio.root / "creatures" / "scout"
    folder.mkdir(parents=True)
    (folder / "config.yaml").write_text(
        "name: scout\nsystem_prompt: You scout.\ntools: [read]\n", encoding="utf-8"
    )
    body = {"config_path": str(folder), "pwd": str(studio.root)}
    started = studio.ask("POST", "/sessions/active/agents", **body)
    sid = started["session_id"]
    cid = started["agent_id"]
    silent = studio.ask(
        "POST", f"/studio/raise/sessions/{sid}/creature", status=201, creature_id=cid
    )
    assert silent["conversation"] == "", "nothing was said yet"
    studio.ask("POST", f"/sessions/{sid}/creatures/{cid}/chat", message="Look around")

    made = studio.ask(
        "POST", f"/studio/raise/sessions/{sid}/creature", status=201, creature_id=cid
    )
    studio.name = made["name"]
    assert studio.name != "scout"
    assert "Look around" in Path(made["conversation"]).read_text(encoding="utf-8")
    assert studio.say("trial", "Hello") == "You scout. (1)"

    name = studio.ask("GET", f"/studio/raise/sessions/{sid}")
    assert not name["there"]
    path = f"/studio/raise/sessions/{sid}/team"
    saved = studio.ask("POST", path, status=201, name="scouts")
    studio.ask("POST", path, status=409, name="scouts")
    studio.ask("POST", path, status=201, name="scouts", replace=True)
    # It is offered under that name now, and its file names its neighbours.
    found = studio.ask("GET", f"/studio/raise/sessions/{sid}")
    assert (found["name"], found["there"]) == ("scouts", True)
    recipe = Path(saved["path"], "terrarium.yaml").read_text(encoding="utf-8")
    [member] = yaml.safe_load(recipe)["terrarium"]["creatures"]
    assert member["base_config"] == "../../creatures/scout"
    again = studio.ask("POST", "/sessions/active/terrariums", config_path=saved["path"])
    # A team that came from the recipe is saved over it.
    found = studio.ask("GET", f"/studio/raise/sessions/{again['terrarium_id']}")
    assert (found["name"], found["there"]) == ("scouts", True)

    # One that came from elsewhere is offered under its own name, whatever was said.
    recipe = yaml.safe_load(recipe)["terrarium"] | {"name": "Tide desk"}
    recipe["creatures"][0]["base_config"] = str(folder)
    other = studio.root / "elsewhere" / "terrarium.yaml"
    other.parent.mkdir()
    other.write_text(yaml.safe_dump({"terrarium": recipe}), encoding="utf-8")
    sid = studio.ask("POST", "/sessions/active/terrariums", config_path=str(other))
    sid = sid["terrarium_id"]
    [one] = studio.ask("GET", f"/sessions/active/{sid}")["creatures"]
    chat = f"/sessions/{sid}/creatures/{one['creature_id']}/chat"
    studio.ask("POST", chat, message="Look around")
    found = studio.ask("GET", f"/studio/raise/sessions/{sid}")
    assert (found["name"], found["there"]) == ("tide-desk", False)


def test_a_creature_is_built_without_a_question_while_kt_asks_before_changes(studio):
    approvals.choose(True)
    made = studio.ask("POST", "/studio/raise/creatures", status=201)
    studio.name = made["name"]
    before = studio.folder() / "config.yaml"
    assert "effort" not in before.read_text(encoding="utf-8")
    path = f"/studio/creatures/{studio.name}"
    assert studio.ask("GET", path)["effective"]["unwritten_prompt"]
    trial = Path(studio.raising("/open", kind="trial")["trial"]["works_in"])
    config = {
        "name": "tea-friend",
        "system_prompt_file": "prompts/system.md",
        "tools": [
            "write",
            "python",
            {
                "name": "brew",
                "type": "custom",
                "module": "./tools/brew.py",
                "class": "Brew",
            },
        ],
    }
    home = "creatures/tea-friend"
    changed = {"path": f"{home}/tools/brew.py", "old": "4 minutes", "new": "5 minutes"}
    outside = studio.root / "outside.txt"

    def write(path: Any, content: str) -> ScriptEntry:
        return ScriptEntry(calls=[("write", {"path": str(path), "content": content})])

    _Model.keeper += [
        ScriptEntry(calls=[("look_at_creature", {})]),
        ScriptEntry(
            calls=[("name_creature", {"name": "tea-friend", "description": "Tea."})]
        ),
        write(f"{home}/tools/brew.py", BREW),
        ScriptEntry(calls=[("edit", changed)]),
        ScriptEntry(calls=[("read", {"path": f"{home}/config.yaml"})]),
        write(f"{home}/config.yaml", yaml.safe_dump(config)),
        ScriptEntry(calls=[("read", {"path": f"{home}/prompts/system.md"})]),
        write(f"{home}/prompts/system.md", "You know tea."),
        ScriptEntry(calls=[("try_tool", {"tool": "brew", "args": {"tea": "oolong"}})]),
        write(trial / "teas.csv", "green"),
        ScriptEntry(calls=[("try_creature", {"message": "How long for green?"})]),
        ScriptEntry("Built."),
        write(outside, "x"),
    ]
    _Model.trial += [
        ScriptEntry(calls=[("brew", {"tea": "green"})]),
        write("list.txt", "green"),
        ScriptEntry(calls=[("python", {"code": "print(6 * 7)"})]),
        ScriptEntry("Five minutes."),
    ]
    assert studio.say("keeper", "幫我泡茶") == "Built."
    assert studio.name == "tea-friend"
    path = f"/studio/creatures/{studio.name}"
    assert not studio.ask("GET", path)["effective"]["unwritten_prompt"]
    assert "oolong: 5 minutes" in _Model.read_by_keeper[-1]
    assert "Five minutes." in _Model.read_by_keeper[-1]
    assert (trial / "teas.csv").exists() and (trial / "list.txt").exists()

    # What leaves the two folders waits for the user.
    studio.say_and_be_asked("keeper", "And a note beside it")
    assert not outside.exists()

    # So does the creature on trial in a folder of the user.
    mine = studio.root.parent / "mine"
    mine.mkdir()
    studio.raising("/works-in", folder=str(mine))
    _Model.trial += [write("list.txt", "green")]
    studio.say_and_be_asked("trial", "Write the list")
    assert not (mine / "list.txt").exists()
