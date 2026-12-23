"""The user deletes pearls: in the open session and, once it is saved, in the Library."""

import json
import re
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from kohakuterrarium.api import deps
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.errors import add_error_handlers
from kohakuterrarium.api.routes.persistence import pearls
from kohakuterrarium.bootstrap import agent_init, llm as bootstrap_llm
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.llm.media.reference import DELETED_PICTURE
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.host_and_worker import host_and_worker
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)

CREATURE = """\
name: alice
system_prompt: "You draw."
controller:
  tool_format: native
input:
  type: none
output:
  type: stdout
tools:
  - name: canvas
    type: builtin
"""


class DrawingLLM(ScriptedLLM):
    """Shows the picture that the newest user message names, then says it is done."""

    def __init__(self, folder: Path) -> None:
        super().__init__()
        self.folder = folder
        self.last_tool_calls: list[NativeToolCall] = []

    async def chat(self, messages, **kwargs):
        request = self._normalize_messages(messages)
        self.call_log.append(request)
        self.call_count += 1
        asked = re.search(r"draw (\w+)", str(request[-1]["content"]))
        drawn = request[-1]["role"] == "user" and asked
        self.last_tool_calls = []
        if drawn:
            path = self.folder / f"{asked[1]}.png"
            shown = json.dumps({"kind": "image", "path": str(path)})
            call = NativeToolCall(f"call_{self.call_count}", "canvas", shown)
            self.last_tool_calls = [call]
        yield "" if drawn else "Done."


def _text(messages: list[dict]) -> str:
    return "\n".join(str(message.get("content")) for message in messages)


@pytest.fixture
def llm(monkeypatch, tmp_path):
    for name, colour in (("chart", "red"), ("map", "blue")):
        Image.new("RGB", (2, 2), colour).save(tmp_path / f"{name}.png")
    made = DrawingLLM(tmp_path)
    for module in (bootstrap_llm, agent_init):
        monkeypatch.setattr(module, "create_llm_provider", lambda *_a, **_k: made)
    return made


@pytest.fixture
def client(monkeypatch, tmp_path, llm):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    engine = Terrarium(session_dir=str(sessions))
    deps.set_service(LocalTerrariumService(engine))
    with TestClient(create_app()) as client:
        yield client
    deps.set_service(None)


def test_a_deleted_pearl_is_gone_everywhere_and_the_creature_learns_of_it(
    client, llm, tmp_path
):
    folder = tmp_path / "alice"
    folder.mkdir()
    (folder / "config.yaml").write_text(CREATURE, encoding="utf-8")
    asked = {"config_path": str(folder), "pwd": str(tmp_path)}
    made = client.post("/api/sessions/active/agents", json=asked).json()
    session = made["session_id"]
    base = f"/api/sessions/{session}/creatures/{made['agent_id']}"

    def say(text: str) -> list[dict]:
        answer = client.post(f"{base}/chat", json={"message": text})
        assert answer.status_code == 200, answer.text
        return llm.call_log[-1]

    def titles() -> list[str]:
        return [one["title"] for one in client.get(f"{base}/pearls").json()["pearls"]]

    def library() -> dict[str, dict]:
        found = client.get("/api/pearls", params={"refresh": True}).json()
        return {one["title"]: one for one in found["pearls"]}

    say("draw chart")
    assert "data:image/png" in _text(say("draw map"))
    chart, drawn_map = client.get(f"{base}/pearls").json()["pearls"]
    note = {"kind": "doc", "title": "Plan", "content": "# Plan"}
    plan = client.post(f"{base}/pearls", json=note).json()["pearl_id"]
    page = {"kind": "page", "title": "Clock", "content": "<p>noon</p>"}
    clock = client.post(f"{base}/pearls", json=page).json()["pearl_id"]
    assert titles() == ["chart.png", "map.png", "Plan", "Clock"]

    # In the session: the answer is the list that is left.
    chart_url = f"{base}/pearls/{chart['pearl_id']}"
    left = client.delete(chart_url)
    assert left.status_code == 200, left.text
    drawn = [version["artifact"] for version in chart["versions"]]
    assert left.json()["deleted"] == {chart["pearl_id"]: drawn}
    assert titles() == ["map.png", "Plan", "Clock"]
    assert client.delete(chart_url).status_code == 404
    version = chart["versions"][0]
    content = f"{chart_url}/versions/{version['version_id']}/content"
    assert client.get(content).status_code == 404
    (artifacts,) = (tmp_path / "sessions").glob("*.artifacts")
    assert not (artifacts / version["artifact"]).exists()

    # The creature reads of it once; its conversation goes on without the picture.
    read = _text(say("what now"))
    assert read.count(f"The user deleted image {chart['pearl_id']}") == 1
    assert read.count(DELETED_PICTURE) == 1 and read.count("data:image/png") == 1
    # An answer that is written again on a new branch does not bring it back.
    assert client.post(f"{base}/regenerate", json={}).status_code == 200
    assert titles() == ["map.png", "Plan", "Clock"]
    # The creature may make it again.
    say("draw chart again")
    assert sorted(titles()) == ["Clock", "Plan", "chart.png", "map.png"]
    assert (artifacts / version["artifact"]).exists()

    # From the Library, while the session runs and after it was closed.
    def delete_in_library(title: str) -> int:
        row = library()[title]
        place = f"{row['session']}/{row['creature']}/{row['pearl_id']}"
        return client.delete(f"/api/pearls/{place}").status_code

    assert delete_in_library("Plan") == 204
    assert sorted(titles()) == ["Clock", "chart.png", "map.png"]
    assert client.delete(f"/api/sessions/active/{session}").status_code == 200
    row = library()["Clock"]
    place = f"{row['session']}/{row['creature']}"
    saved = client.get(f"/api/pearls/{place}/{clock}").json()
    assert (saved["html"], saved["number"]) == ("<p>noon</p>", 1)
    assert client.delete(f"/api/pearls/{place}/{plan}").status_code == 404
    assert client.delete("/api/pearls/nowhere/alice/x").status_code == 404
    for title in ("map.png", "Clock"):
        assert delete_in_library(title) == 204
    assert list(library()) == ["chart.png"]
    assert client.get(f"/api/pearls/{place}/{clock}").status_code == 404

    # Resumed, the creature reads of all that was deleted meanwhile.
    resumed = client.post(f"/api/sessions/{row['session']}/resume")
    assert resumed.status_code == 200, resumed.text
    session = resumed.json()["instance_id"]
    (creature,) = client.get(f"/api/sessions/{session}/pearls").json()["creatures"]
    base = f"/api/sessions/{session}/creatures/{creature}"
    read = _text(say("and now"))
    for pearl in (f"doc {plan}", f"image {drawn_map['pearl_id']}", f"page {clock}"):
        assert read.count(f"The user deleted {pearl}") == 1
    assert titles() == ["chart.png"]


@asynccontextmanager
async def _library(one):
    """The Library's routes of the server ``one``."""
    app = FastAPI()
    add_error_handlers(app)
    app.dependency_overrides[deps.get_service] = lambda: one.service
    app.dependency_overrides[deps.resolve_request_session_dir] = lambda: one.sessions
    app.include_router(pearls.router, prefix="/api/pearls")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
        yield http


async def test_a_pearl_of_another_machine_is_deleted_there_and_in_the_copy_here(
    tmp_path, monkeypatch
):
    async with host_and_worker(tmp_path, monkeypatch) as one, _library(one) as http:
        there = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="far"), on_node="w1"
        )
        far = one.engine.get_creature(there.creatures[0]["creature_id"])
        ids = {}
        for title in ("First", "Second", "Third"):
            made = await one.service.make_pearl(
                far.creature_id, kind="doc", title=title, content=f"# {title}"
            )
            ids[title] = made["pearl_id"]
        copy = one.sessions / "mirror" / f"{there.session_id}.artifacts"
        folders = [far.agent.session_store.artifacts_dir, copy]

        def texts(folder: Path) -> set[str]:
            found = set()
            for file in folder.rglob("*.md"):
                # Windows lends no file that is being put in its place.
                with suppress(OSError):
                    found.add(file.read_text("utf-8"))
            return found

        def place(title: str) -> str:
            return f"/api/pearls/{there.session_id}/far/{ids[title]}"

        async def titles() -> set[str]:
            found = await http.get("/api/pearls", params={"refresh": True})
            return {row["title"] for row in found.json()["pearls"]}

        everything = {"# First", "# Second", "# Third"}
        await wait_until(lambda: texts(copy) == everything)
        assert (await http.delete(place("First"))).status_code == 204
        left = {"# Second", "# Third"}
        await wait_until(lambda: [texts(one) for one in folders] == [left, left])
        assert ids["First"] in far.agent.waiting_slip("canvas", ids["First"]).text
        assert await titles() == {"Second", "Third"}

        # While its machine is away it can be read here, and not deleted.
        await one.leave()
        read = await http.get(place("Second"))
        assert read.json()["text"] == "# Second"
        assert (await http.delete(place("Second"))).status_code == 409
        assert texts(copy) == left

        # Once the session is closed, the copy here is the session.
        await one.come_back()
        await one.service.list_creatures()
        await lifecycle.stop_session(one.service, there.session_id)
        assert (await http.delete(place("Second"))).status_code == 204
        assert texts(copy) == {"# Third"}
        assert await titles() == {"Third"}
