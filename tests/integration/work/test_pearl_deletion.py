"""The user deletes pearls: in the open session and, once it is saved, on their page.

What another machine still sends, or recorded alone, brings nothing deleted back.
"""

import asyncio
import json
import os
import re
import shutil
import threading
from contextlib import closing, suppress
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from kohakuterrarium.api import deps
from kohakuterrarium.api.app import create_app
from kohakuterrarium.bootstrap import agent_init, llm as bootstrap_llm
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.slips.saved import drop_slips, saved_rows
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.llm.media.reference import DELETED_PICTURE
from kohakuterrarium.llm.media.stored import KEPT_FOLDER
from kohakuterrarium.session.artifact_sync import receive
from kohakuterrarium.session.conversation.chosen import persist_branch_view
from kohakuterrarium.session.pearls import shelf
from kohakuterrarium.session.pearls.record import new_version
from kohakuterrarium.session.pearls.shelf import pearls_of_file
from kohakuterrarium.session.pearls.told import NOTED_BY
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.node.sessions.stopping import stop_session
from kohakuterrarium.studio.persistence.artifacts import kept_copy
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.deleting import delete_session
from kohakuterrarium.studio.sessions.pearls.copies import writer_of
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from tests.helpers.machines.host_and_worker import another_worker, host_and_worker
from tests.helpers.creatures.pearl_pages import pearl_pages
from tests.helpers.sessions.slow_opening import being_opened
from tests.helpers.waiting import wait_for_answer, wait_until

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
    """Shows the picture or writes the text that the newest user message names."""

    def __init__(self, folder: Path) -> None:
        super().__init__()
        self.folder = folder
        self.last_tool_calls: list[NativeToolCall] = []

    async def chat(self, messages, **kwargs):
        request = self._normalize_messages(messages)
        self.call_log.append(request)
        self.call_count += 1
        asked = re.search(r"(draw|write) (\w+)", str(request[-1]["content"]))
        drawn = request[-1]["role"] == "user" and asked
        self.last_tool_calls = []
        if drawn:
            path = self.folder / f"{asked[2]}.png"
            shown = {"kind": "image", "path": str(path)}
            if asked[1] == "write":
                shown = {"kind": "doc", "title": asked[2], "content": "Dear all"}
            name = f"call_{self.call_count}"
            call = NativeToolCall(name, "canvas", json.dumps(shown))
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


def _start(client, tmp_path) -> tuple[str, str]:
    """A session with alice: its id, and the address of the creature."""
    folder = tmp_path / "alice"
    folder.mkdir()
    (folder / "config.yaml").write_text(CREATURE, encoding="utf-8")
    asked = {"config_path": str(folder), "pwd": str(tmp_path)}
    made = client.post("/api/sessions/active/agents", json=asked).json()
    session = made["session_id"]
    return session, f"/api/sessions/{session}/creatures/{made['agent_id']}"


def test_the_copies_of_a_fork_are_one_card_until_one_is_changed(client, tmp_path):
    session, base = _start(client, tmp_path)

    def cards(**asked) -> list[tuple[str, int]]:
        """The title of each card, and for how many sessions it stands."""
        listed.update(client.get("/api/pearls", params=asked).json())
        return [(one["title"], len(one["in_sessions"])) for one in listed["pearls"]]

    listed: dict = {}
    client.post(f"{base}/chat", json={"message": "draw chart"})
    text = "# Garden\n\nTrim the hedge\n"
    note = {"kind": "doc", "title": "Plan", "content": text}
    note = client.post(f"{base}/pearls", json=note).json()
    page = {"kind": "page", "title": "Clock", "content": "<p class=hedge>12:05</p>"}
    client.post(f"{base}/pearls", json=page)
    everything = [("Clock", 1), ("Plan", 1), ("chart.png", 1)]
    assert cards(refresh=True) == everything
    assert [one["made_by"] for one in listed["pearls"]] == ["user", "user", "creature"]
    first = listed["pearls"][0]["session"]

    # The text is searched too, and named as the reason where nothing else fits.
    assert cards(search="HEDGE") == [("Plan", 1)]
    assert listed["pearls"][0]["in_text"] == ["hedge"]
    assert cards(search="plan alice") == [("Plan", 1)]
    assert listed["pearls"][0]["in_text"] == []
    assert cards(search="hedge castle") == []
    assert cards(search="plan", title_only=True) == [("Plan", 1)]
    assert cards(search="hedge", title_only=True) == []
    assert cards(search="alice", title_only=True) == []
    ((project, name, _),) = [one.values() for one in listed["projects"]]
    assert (name, cards(project=project)) == (tmp_path.name, everything)
    assert cards(project="none") == []

    events = client.get(f"{base}/history").json()["events"]
    last = max(event.get("event_id") or 0 for event in events)
    forked = client.post(f"/api/sessions/{first}/fork", json={"at_event_id": last})
    assert forked.status_code == 201, forked.text
    assert cards(refresh=True) == [(title, 2) for title, _ in everything]
    assert listed["total"] == 3
    fork = next(name for name in listed["pearls"][0]["in_sessions"] if name != first)

    # Changed by the user, a text stays what the creature made.
    client.post(f"{base}/chat", json={"message": "write letter"})
    letter = client.get(f"{base}/pearls").json()["pearls"][-1]
    changed = {"based_on": letter["versions"][0]["version_id"], "content": "Hello"}
    address = f"{base}/pearls/{letter['pearl_id']}/versions"
    assert client.post(address, json=changed).status_code == 200
    found = cards(refresh=True, search="letter", title_only=True)
    assert found == [("letter", 1)]
    pearl = listed["pearls"][0]
    assert [pearl[key] for key in ("excerpt", "made_by")] == ["Hello", "creature"]
    client.delete(f"{base}/pearls/{letter['pearl_id']}")

    # A new version makes a pearl of its own.
    changed = {"based_on": note["pearls"][-1]["versions"][0]["version_id"]}
    changed |= {"content": "# Garden\n\nDone\n"}
    address = f"{base}/pearls/{note['pearl_id']}/versions"
    assert client.post(address, json=changed).status_code == 200
    apart = [("Plan", 1), ("Clock", 2), ("Plan", 1), ("chart.png", 2)]
    assert cards(refresh=True) == apart
    assert cards(search="hedge") == [("Plan", 1)]
    assert listed["pearls"][0]["in_sessions"] == [fork]
    # Without one of its copies the card stands for the other.
    chart = client.get(f"{base}/pearls").json()["pearls"][0]
    gone = client.delete(f"/api/pearls/{first}/alice/{chart['pearl_id']}")
    assert gone.status_code == 200, gone.text
    assert cards(refresh=True, kind="image") == [("chart.png", 1)]

    # A sentence from the middle is found and shown, of a page what its reader sees.
    novel = "It rained.\n" * 3000 + "Then a wren sang in the ivy.\n" + "Rain.\n" * 99
    board = (
        "<style>.wren{}</style><script>let zebra</script><p>One w<b>ren</b> flew</p>"
    )
    for kind, title, content in (("doc", "Novel", novel), ("page", "Board", board)):
        asked = {"kind": kind, "title": title, "content": content}
        assert client.post(f"{base}/pearls", json=asked).status_code == 200
    assert cards(refresh=True, search="wren sang") == [("Novel", 1)]
    assert listed["pearls"][0]["excerpt"].startswith("Then a wren sang in the ivy.")
    assert cards(search="wren") == [("Board", 1), ("Novel", 1)]
    assert listed["pearls"][0]["excerpt"] == "One wren flew"
    assert (cards(search="zebra"), listed["cut"]) == ([], 0)
    # The title counts before the text, and a word before a part of one.
    for title, content in (("Wren", "x"), ("Notes", "wrens"), ("Bird", "awren")):
        asked = {"kind": "doc", "title": title, "content": content}
        assert client.post(f"{base}/pearls", json=asked).status_code == 200
    nearest = ["Wren", "Notes", "Board", "Novel", "Bird"]
    assert [title for title, _ in cards(refresh=True, search="wren")] == nearest
    # What stands behind the bound is not found, and the answer says that it may be there.
    log = {"kind": "code", "title": "Log", "content": "tick " * 50_000 + "magpie"}
    assert client.post(f"{base}/pearls", json=log).status_code == 200
    assert (cards(refresh=True, search="magpie"), listed["cut"]) == ([], 1)
    assert (cards(search="magpie", kind="doc"), listed["cut"]) == ([], 0)
    assert (cards(search="tick"), listed["cut"]) == ([("Log", 1)], 0)

    # A window that still shows a deleted session deletes no pearl of its fork.
    assert client.delete(f"/api/sessions/active/{session}").status_code == 200
    assert client.delete(f"/api/sessions/{first}").status_code == 200
    gone = client.delete(f"/api/pearls/{first}/alice/{chart['pearl_id']}")
    assert gone.status_code == 404
    assert cards(refresh=True, kind="image") == [("chart.png", 1)]


def test_a_deleted_pearl_is_gone_everywhere_and_the_creature_learns_of_it(
    client, llm, tmp_path
):
    session, base = _start(client, tmp_path)

    def say(text: str) -> list[dict]:
        answer = client.post(f"{base}/chat", json={"message": text})
        assert answer.status_code == 200, answer.text
        return llm.call_log[-1]

    def titles() -> list[str]:
        return [one["title"] for one in client.get(f"{base}/pearls").json()["pearls"]]

    def listed_everywhere() -> dict[str, dict]:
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
    # Its card in the chat brings it back, with its picture for the creature.
    assert left.json()["returnable"] == {chart["pearl_id"]: version["version_id"]}
    back = client.post(f"{chart_url}/versions/{version['version_id']}/restore")
    assert back.status_code == 200, back.text
    assert chart in back.json()["pearls"] and not back.json()["deleted"]
    assert client.get(content).status_code == 200
    read = _text(say("and now"))
    assert read.count(f"brought back image {chart['pearl_id']}") == 1
    assert read.count(DELETED_PICTURE) == 0 and read.count("data:image/png") == 2
    # One that comes back before the creature read of its deletion is no news.
    client.delete(chart_url)
    client.post(f"{chart_url}/versions/{version['version_id']}/restore")
    assert _text(say("and then")).count(chart["pearl_id"]) == read.count(
        chart["pearl_id"]
    )
    assert client.delete(chart_url).status_code == 200
    # An answer that is written again on a new branch does not bring it back.
    assert client.post(f"{base}/regenerate", json={}).status_code == 200
    assert titles() == ["map.png", "Plan", "Clock"]
    # The creature may make it again.
    say("draw chart again")
    assert sorted(titles()) == ["Clock", "Plan", "chart.png", "map.png"]
    assert (artifacts / version["artifact"]).exists()

    # On the page of the pearls, while the session runs and after it was closed.
    def delete_on_page(title: str) -> int:
        row = listed_everywhere()[title]
        place = f"{row['session']}/{row['creature']}/{row['pearl_id']}"
        return client.delete(f"/api/pearls/{place}").status_code

    assert delete_on_page("Plan") == 200
    assert sorted(titles()) == ["Clock", "chart.png", "map.png"]
    assert client.delete(f"/api/sessions/active/{session}").status_code == 200
    row = listed_everywhere()["Clock"]
    place = f"{row['session']}/{row['creature']}"
    saved = client.get(f"/api/pearls/{place}/{clock}").json()
    assert (saved["pearl"]["title"], saved["running"]) == ("Clock", None)
    assert client.delete(f"/api/pearls/{place}/{plan}").status_code == 404
    assert client.delete("/api/pearls/nowhere/alice/x").status_code == 404
    for title in ("map.png", "Clock"):
        assert delete_on_page(title) == 200
    assert list(listed_everywhere()) == ["chart.png"]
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


def texts(folder: Path) -> set[str]:
    """What the documents of the session in ``folder`` say."""
    found = set()
    for file in folder.rglob("*.md"):
        if KEPT_FOLDER in file.parts:
            continue
        # Windows lends no file that is being put in its place.
        with suppress(OSError):
            found.add(file.read_text("utf-8"))
    return found


def marks(folder: Path) -> dict[str, int]:
    """The marks of deleted files below ``folder``, and the millisecond of each."""
    return {
        file.name: file.stat().st_mtime_ns // 10**6
        for file in folder.rglob("*.deleted")
    }


async def wait_until_true(ask, expected, tries=100) -> None:
    """Return once ``ask()`` answers ``expected``."""
    for _ in range(tries):
        if await ask() == expected:
            return
        await asyncio.sleep(0.05)
    assert await ask() == expected


async def test_a_pearl_of_another_machine_is_deleted_there_and_in_the_copy_here(
    tmp_path, monkeypatch
):
    async with host_and_worker(tmp_path, monkeypatch) as one, pearl_pages(one) as http:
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

        def place(title: str) -> str:
            return f"/api/pearls/{there.session_id}/far/{ids[title]}"

        async def titles() -> set[str]:
            found = await http.get("/api/pearls", params={"refresh": True})
            return {row["title"] for row in found.json()["pearls"]}

        everything = {"# First", "# Second", "# Third"}
        await wait_until(lambda: texts(copy) == everything)
        assert (await http.delete(place("First"))).status_code == 200
        left = {"# Second", "# Third"}
        await wait_until(lambda: [texts(one) for one in folders] == [left, left])
        assert ids["First"] in far.agent.waiting_slip("canvas", ids["First"]).text
        assert await titles() == {"Second", "Third"}

        # Brought back, it is in both places again, and deleted once more in both.
        gone = await one.service.list_pearls(far.creature_id)
        newest = gone["returnable"][ids["First"]]
        await one.service.restore_pearl(
            far.creature_id, pearl_id=ids["First"], version_id=newest
        )
        await wait_until(lambda: [texts(one) for one in folders] == [everything] * 2)
        await wait_until_true(titles, {"First", "Second", "Third"})
        assert (await http.delete(place("First"))).status_code == 200
        await wait_until(lambda: [texts(one) for one in folders] == [left, left])

        # While its machine is away it goes from here at once, also for good.
        await one.leave()
        read = (await http.get(place("Second"))).json()
        assert (read["pearl"]["title"], read["away"]) == ("Second", True)
        gone = await http.delete(place("Second"))
        assert gone.json() == {"node": "w1", "node_waits": True}
        assert (texts(copy), await titles()) == ({"# Third"}, {"Third"})
        assert (await http.get(place("Second"))).status_code == 404
        # There it is changed meanwhile, and something new is made.
        away = LocalTerrariumService(one.engine)
        second = (await away.list_pearls(far.creature_id))["pearls"][0]["versions"][0]
        changed = {"based_on": second["version_id"], "content": "# Second, again"}
        await away.save_pearl(far.creature_id, pearl_id=ids["Second"], **changed)
        made = await away.make_pearl(
            far.creature_id, kind="doc", title="Fourth", content="# Fourth"
        )
        ids["Fourth"] = made["pearl_id"]
        await one.restart_host()
        assert await titles() == {"Third"}
        # Back, it deletes the pearl with what was changed, and nothing else.
        await one.come_back()
        left = {"# Third", "# Fourth"}
        await wait_until(lambda: [texts(one) for one in folders] == [left, left])
        assert ids["Second"] in far.agent.waiting_slip("canvas", ids["Second"]).text
        await one.service.list_creatures()
        await wait_until_true(titles, {"Third", "Fourth"})
        # A picture made again has the same id: that one is not deleted.
        store = far.agent.session_store
        store.write_artifact("pearls/again.md", b"# Again")
        again = new_version(
            ids["Second"], "doc", "Again", "pearls/again.md", media_type="text/markdown"
        )
        store.append_event("far", "pearl_version", again)
        await wait_until_true(titles, {"Third", "Fourth", "Again"})
        await wait_for_answer(
            lambda: http.delete(place("Second")), lambda now: now.status_code == 200
        )

        # The same once the session was closed: no copy keeps it.
        await lifecycle.stop_session(one.service, there.session_id)
        gone = await http.delete(place("Third"))
        assert gone.json() == {"node": "", "node_waits": False}
        assert [texts(one) for one in folders] == [{"# Fourth"}] * 2
        # Also while the copy here is just being opened, as for what was still on its way.
        await one.leave()
        one.service.mirror.release(there.session_id)
        file = copy.with_suffix(".kohakutr")
        with monkeypatch.context() as short:
            # When that takes long the list says that it has yet to read it.
            short.setattr(shelf, "OPENING_SECONDS", 0)
            async with being_opened(file, monkeypatch, writes=True):
                assert (await http.get("/api/pearls")).json()["unread"] == 1
        async with being_opened(file, monkeypatch, writes=True, until_asked=True):
            assert await titles() == {"Fourth"}
        assert await titles() == {"Fourth"}


@pytest.mark.parametrize("late", ["artifacts", "artifact_end"])
async def test_what_a_stopped_session_still_sends_brings_no_deleted_pearl_back(
    tmp_path, monkeypatch, late
):
    """Its machine compares the files, or sends one, while the pearl is deleted here."""
    async with host_and_worker(tmp_path, monkeypatch) as one, pearl_pages(one) as http:
        there = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="far"), on_node="w1"
        )
        far = one.engine.get_creature(there.creatures[0]["creature_id"])
        for title in ("Old", "Kept"):
            made = await one.service.make_pearl(
                far.creature_id, kind="doc", title=title, content=f"# {title}"
            )
            if title == "Old":
                old = made["pearl_id"]
        folder = far.agent.session_store.artifacts_dir
        copy = one.sessions / "mirror" / f"{there.session_id}.artifacts"
        await wait_until(lambda: texts(copy) == {"# Old", "# Kept"})
        # A file with another time is sent again after the stop.
        [file] = [f for f in folder.rglob("*.md") if f.read_text("utf-8") == "# Old"]
        os.utime(file, (1, 1))

        request, node_call = one.client.request, one.service.node_call
        deleted_here, waits, sent = asyncio.Event(), asyncio.Event(), asyncio.Event()
        shown = []

        async def held_request(*args, **kwargs):
            if kwargs["type"] == late:
                waits.set()
                await deleted_here.wait()
            answer = await request(*args, **kwargs)
            if deleted_here.is_set() and kwargs["type"] == "ends":
                sent.set()
            return answer

        async def held_call(op, *args, **kwargs):
            if op == "sessions.delete_pearl_copies":
                here = [texts(copy)]
                deleted_here.set()
                await sent.wait()
                shown.extend([*here, texts(copy)])
            return await node_call(op, *args, **kwargs)

        monkeypatch.setattr(one.client, "request", held_request)
        monkeypatch.setattr(one.service, "node_call", held_call)
        await lifecycle.stop_session(one.service, there.session_id)
        await waits.wait()
        gone = await http.delete(f"/api/pearls/{there.session_id}/far/{old}")
        assert gone.json() == {"node": "", "node_waits": False}
        # Also before its machine deleted it, and while that still sends.
        assert [*shown, texts(folder), texts(copy)] == [{"# Kept"}] * 4


@pytest.mark.parametrize("asked", ["page", "session"])
@pytest.mark.parametrize("line", ["breaks after", "breaks before", "holds"])
async def test_the_answer_is_true_when_the_line_to_the_running_session_breaks(
    tmp_path, monkeypatch, asked, line
):
    """The line breaks around the answer, or a file crosses with the deletion."""
    async with host_and_worker(tmp_path, monkeypatch) as one, pearl_pages(one) as http:
        there = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="far"), on_node="w1"
        )
        sid, cid = there.session_id, there.creatures[0]["creature_id"]
        store = one.engine.get_creature(cid).agent.session_store
        ids = {}
        for title in ("Old", "Kept"):
            made = await one.service.make_pearl(
                cid, kind="doc", title=title, content=f"# {title}"
            )
            ids[title] = made["pearl_id"]
        copy = one.sessions / "mirror" / f"{sid}.artifacts"
        folder = store.artifacts_dir
        await wait_until(lambda: texts(copy) == {"# Old", "# Kept"})
        in_session = f"/api/sessions/{sid}/creatures/{cid}/pearls"

        async def shown() -> set[str]:
            """What the page and the session list."""
            found = await http.get("/api/pearls", params={"refresh": True})
            listed = {row["title"] for row in found.json()["pearls"]}
            here = await http.get(in_session)
            return listed | {pearl["title"] for pearl in here.json()["pearls"]}

        assert await shown() == {"Old", "Kept"}

        # Nothing of the deletion reaches the copy by itself.
        go_on, arrived = asyncio.Event(), []
        request, notify = one.client.request, one.client.notify_over

        async def held_request(*args, **kwargs):
            if line != "holds":
                await go_on.wait()
            elif kwargs["type"] == "artifact_end" and not arrived:
                arrived.append("asked")
                await go_on.wait()
                await wait_until(
                    lambda: any(
                        e.get("change") == {"kind": "deleted"}
                        for e in one.service.mirror.store_for(sid).get_events("far")
                    )
                )
                answer = await request(*args, **kwargs)
                arrived.append(texts(copy))
                return answer
            return await request(*args, **kwargs)

        async def held_notify(*args, **kwargs):
            if line != "holds":
                await go_on.wait()
            return await notify(*args, **kwargs)

        monkeypatch.setattr(one.client, "request", held_request)
        monkeypatch.setattr(one.client, "notify_over", held_notify)
        if line == "holds":
            # The same text saved again is on its way.
            [file] = [f for f in folder.rglob("*.md") if "Old" in f.read_text("utf-8")]
            store.write_artifact(file.relative_to(folder).as_posix(), b"# Old")
            await wait_until(lambda: arrived)
        call = one.service.node_call

        async def cut_call(op, *args, **kwargs):
            if op != "sessions.delete_pearl" or line != "breaks before":
                return await call(op, *args, **kwargs)
            one.wire.mute_worker()
            asking = asyncio.create_task(call(op, *args, **kwargs))
            await wait_until(lambda: texts(folder) == {"# Kept"})
            await one.leave()
            return await asking

        monkeypatch.setattr(one.service, "node_call", cut_call)

        at = f"/api/pearls/{sid}/far" if asked == "page" else in_session
        gone = (await http.delete(f"{at}/{ids['Old']}")).json()
        waits = line == "breaks before"
        assert bool(gone.get("node_waits")) == waits
        assert gone.get("node", "") == ("w1" if waits else "")
        assert (texts(folder), texts(copy)) == ({"# Kept"}, {"# Kept"})
        if asked == "session":
            assert [pearl["title"] for pearl in gone["pearls"]] == ["Kept"]
        if line == "holds":
            go_on.set()
            await wait_until(lambda: len(arrived) == 2)
            assert arrived[1] == {"# Kept"}
        elif not waits:
            await one.leave()
        assert await shown() == {"Kept"}
        if line != "holds":
            go_on.set()
            await one.come_back()
            await one.service.list_creatures()
            await wait_until(lambda: marks(copy) == marks(folder))
        assert await shown() == {"Kept"}
        assert (texts(folder), texts(copy)) == ({"# Kept"}, {"# Kept"})


async def test_the_same_text_kept_again_before_the_answer_stays(tmp_path, monkeypatch):
    """Its file has the name of the deleted one, and is already in the copy."""
    async with host_and_worker(tmp_path, monkeypatch) as one, pearl_pages(one) as http:
        there = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="far"), on_node="w1"
        )
        sid, cid = there.session_id, there.creatures[0]["creature_id"]
        again = {"kind": "doc", "title": "Again", "content": "# Same"}
        first = await one.service.make_pearl(cid, **{**again, "title": "First"})
        copy = one.sessions / "mirror" / f"{sid}.artifacts"
        await wait_until(lambda: texts(copy) == {"# Same"})
        call = one.service.node_call

        async def slow_answer(op, *args, **kwargs):
            answer = await call(op, *args, **kwargs)
            if op == "sessions.delete_pearl":
                await wait_until(lambda: marks(copy))
                await one.service.make_pearl(cid, **again)
                await wait_until(lambda: texts(copy) == {"# Same"})
            return answer

        monkeypatch.setattr(one.service, "node_call", slow_answer)
        await http.delete(f"/api/pearls/{sid}/far/{first['pearl_id']}")
        assert (texts(copy), marks(copy)) == ({"# Same"}, {})
        found = await http.get("/api/pearls", params={"refresh": True})
        assert [row["title"] for row in found.json()["pearls"]] == ["Again"]


async def test_a_deleted_pearl_stays_away_wherever_its_session_goes_on(
    tmp_path, monkeypatch, llm
):
    """Its machine ended it, lost its file, or a session goes on here meanwhile."""
    async with host_and_worker(tmp_path, monkeypatch) as one, pearl_pages(one) as http:
        away = LocalTerrariumService(one.engine)

        async def start(name: str) -> tuple[str, str, Path]:
            """A session on the worker with the pearls Old and Kept."""
            made = await lifecycle.start_creature(
                one.service, config=AgentConfig(name=name), on_node="w1"
            )
            far = made.creatures[0]["creature_id"]
            for title in ("Old", "Kept"):
                await one.service.make_pearl(
                    far, kind="doc", title=title, content=f"# {title} of {name}"
                )
            path = Path(one.engine.get_creature(far).agent.session_store.path)
            return made.session_id, far, path

        async def titles() -> dict[str, set[str]]:
            found = await http.get("/api/pearls", params={"refresh": True})
            shown: dict[str, set[str]] = {}
            for row in found.json()["pearls"]:
                shown.setdefault(row["creature"], set()).add(row["title"])
            return shown

        ended, lost, moved = [await start(name) for name in ("ended", "lost", "moved")]
        both = {"Old", "Kept"}
        await wait_until_true(titles, dict.fromkeys(("ended", "lost", "moved"), both))
        await one.leave()
        # What the host has not heard of yet is not lost with the deletion.
        await away.make_pearl(ended[1], kind="doc", title="Late", content="# Late")
        rows = (await http.get("/api/pearls")).json()["pearls"]
        for row in rows:
            if row["title"] == "Old":
                place = f"{row['session']}/{row['creature']}/{row['pearl_id']}"
                assert (await http.delete(f"/api/pearls/{place}")).json()["node_waits"]
        assert await titles() == dict.fromkeys(("ended", "lost", "moved"), {"Kept"})
        for session_id, _far, path in (ended, lost):
            await stop_session(away, session_id=session_id)
        for file in lost[2].parent.glob(f"{lost[2].name}*"):
            file.unlink()
        shutil.rmtree(lost[2].with_suffix(".artifacts"))

        # Here the session goes on, and its creature may use the same name again.
        asked = {"pwd": str(tmp_path)}
        here = await http.post(f"/api/sessions/{moved[0]}/resume", json=asked)
        assert here.status_code == 200, here.text
        (creature,) = one.node.engine.list_creatures()
        found = await one.service.list_pearls(creature.creature_id)
        assert [pearl["title"] for pearl in found["pearls"]] == ["Kept"]
        agent = creature.agent
        (deleted,) = found["deleted"]
        assert deleted in agent.waiting_slip("canvas", deleted).text

        here, there = one.sessions / "mirror", ended[2].parent
        left = {"# Late", *(f"# Kept of {name}" for name in ("ended", "lost", "moved"))}

        async def said() -> set[str]:
            return texts(here) | texts(there)

        async def said_by_any() -> set[str]:
            return await said() - {""}

        # Somebody reads one while it is deleted there: its text goes all the same.
        [old] = [f for f in there.rglob("*.md") if f.read_text() == "# Old of ended"]
        with old.open("rb") as reader:
            await one.come_back()
            await wait_until_true(
                titles, {"ended": {"Kept", "Late"}, "lost": {"Kept"}, "moved": {"Kept"}}
            )
            await wait_until_true(said_by_any, left)
            reader.read()
        await wait_until_true(said, left)


@pytest.mark.parametrize("away", [True, False], ids=["it was away", "asked at once"])
@pytest.mark.parametrize("before", ["deletion_in", "delete_files", "closed"])
async def test_a_session_that_stops_while_its_pearl_is_deleted_loses_it_too(
    tmp_path, monkeypatch, away, before
):
    """Its machine stops it before the deletion is recorded, before the file goes, or has
    stopped it and not closed its file yet."""
    async with host_and_worker(tmp_path, monkeypatch) as one, pearl_pages(one) as http:
        made = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="far"), on_node="w1"
        )
        session, far = made.session_id, made.creatures[0]["creature_id"]
        ids = {}
        for title in ("Old", "Kept"):
            kept = await one.service.make_pearl(
                far, kind="doc", title=title, content=f"# {title}"
            )
            ids[title] = kept["pearl_id"]
        store = one.engine.get_creature(far).agent.session_store
        path, folder = Path(store.path), store.artifacts_dir
        copy = one.sessions / "mirror" / f"{session}.artifacts"
        await wait_until(lambda: texts(copy) == {"# Old", "# Kept"})
        run, acquire = store.run, FileLock.acquire
        loop, closing_it, met = (
            asyncio.get_running_loop(),
            asyncio.Event(),
            asyncio.Event(),
        )

        def stop():
            away = LocalTerrariumService(one.engine)
            return stop_session(away, session_id=session)

        async def stops_first(fn, *args, **kwargs):
            if fn.__name__ == before:
                store.run = run
                await stop()
            elif before == "closed" and fn.__name__ == "take_left_events":
                closing_it.set()
                await met.wait()
            return await run(fn, *args, **kwargs)

        def told_when_busy(lock):
            try:
                acquire(lock)
            except FileLockBusy:
                if lock.path.name == f"{path.name}.lock":
                    loop.call_soon_threadsafe(met.set)
                raise

        store.run = stops_first
        monkeypatch.setattr(FileLock, "acquire", told_when_busy)
        if away:
            await one.leave()
        if before == "closed":
            stopping = asyncio.create_task(stop())
            await closing_it.wait()
        gone = await http.delete(f"/api/pearls/{session}/far/{ids['Old']}")
        assert gone.json() == {"node": "w1" if away else "", "node_waits": away}
        if away:
            await one.come_back()
        if before == "closed":
            await stopping
        gone_everywhere = [{"# Kept"}] * 2
        await wait_until(lambda: [texts(folder), texts(copy)] == gone_everywhere)
        await same_records(one.sessions / "mirror" / path.name, path)
        with closing(SessionStore.open_readonly(path)) as saved:
            deleted = [
                event
                for event in saved.get_events("far")
                if event.get("change") == {"kind": "deleted"}
            ]
            (slip,) = saved_rows(saved, "far")
        assert [event["pearl_id"] for event in deleted] == [ids["Old"]]
        assert ids["Old"] in slip["slip_text"]
        found = await http.get("/api/pearls", params={"refresh": True})
        assert [row["title"] for row in found.json()["pearls"]] == ["Kept"]


def recorded(path: Path) -> list[tuple]:
    """What a session file records, in order."""
    store = SessionStore.open_readonly(path)
    try:
        return [
            (event["type"], event.get("version_id"), event.get("content"))
            for event in store.get_events("far")
        ]
    finally:
        store.close(update_status=False)


async def same_records(one: Path, other: Path) -> None:
    """Return once both files record the same; fail with the difference."""
    with suppress(TimeoutError, AssertionError):
        await wait_until(lambda: recorded(one) == recorded(other))
    assert recorded(one) == recorded(other)


async def test_what_a_machine_did_meanwhile_arrives_though_its_session_was_not_resumed(
    tmp_path, monkeypatch, llm
):
    """A deletion that waits, then a resume that fails here and on another machine."""
    async with (
        host_and_worker(tmp_path, monkeypatch) as one,
        pearl_pages(one) as http,
        another_worker(one, "w2", tmp_path / "w2") as second,
    ):
        made = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="far"), on_node="w1"
        )
        session, far = made.session_id, made.creatures[0]["creature_id"]
        for title in ("Old", "Kept"):
            await one.service.make_pearl(far, kind="doc", title=title, content=title)
        there = Path(one.engine.get_creature(far).agent.session_store.path)
        here = one.sessions / "mirror" / there.name

        async def titles() -> list[str]:
            found = await http.get("/api/pearls", params={"refresh": True})
            return sorted(row["title"] for row in found.json()["pearls"])

        async def delete(title: str) -> str:
            rows = (await http.get("/api/pearls")).json()["pearls"]
            (row,) = [row for row in rows if row["title"] == title]
            place = f"{session}/far/{row['pearl_id']}"
            assert (await http.delete(f"/api/pearls/{place}")).json()["node_waits"]
            return row["pearl_id"]

        async def resume(node: str) -> httpx.Response:
            asked = {"pwd": str(tmp_path), "on_node": node}
            return await http.post(f"/api/sessions/{session}/resume", json=asked)

        await wait_until_true(titles, ["Kept", "Old"])
        await one.leave()
        old = await delete("Old")
        with monkeypatch.context() as broken:
            broken.setattr(Creature, "start", _does_not_start)
            for node, engine in (("_host", as_engine(one.service)), ("w2", second)):
                failed = await resume(node)
                assert failed.is_error, failed.text
                assert "does not start" in failed.json()["detail"]
                assert not engine.list_creatures()
        assert await titles() == ["Kept"]
        away = LocalTerrariumService(one.engine)
        await away.make_pearl(far, kind="doc", title="Late", content="Late")
        await one.restart_worker()
        await wait_until_true(titles, ["Kept", "Late"])
        await same_records(here, there)

        # Moved for good, the creature there knows of the deletion, and so does this copy.
        await one.leave()
        await delete("Kept")
        # The machine left between the record of the first one and the word to its creature.
        async with writer_of(here, one.service.mirror, (session,)) as copy:
            await copy.run(drop_slips, copy, "far", old, NOTED_BY)
        moved = await resume("w2")
        assert moved.status_code == 200, moved.text
        (creature,) = second.list_creatures()
        found = await one.service.list_pearls(creature.creature_id)
        assert [pearl["title"] for pearl in found["pearls"]] == ["Late"]
        waiting = [
            creature.agent.waiting_slip("canvas", pearl_id)
            for pearl_id in found["deleted"]
        ]
        # It had not heard of the first deletion yet either.
        told = [slip.text for slip in waiting if slip]
        assert len(told) == 2
        assert all(any(name in text for text in told) for name in ("Old", "Kept"))
        await one.service.make_pearl(
            creature.creature_id, kind="doc", title="Later", content="Later"
        )
        await wait_until_true(titles, ["Late", "Later"])
        path = Path(creature.agent.session_store.path)
        await same_records(here, path)


async def _does_not_start(_creature):
    raise RuntimeError("it does not start today")


async def test_what_a_machine_recorded_alone_brings_no_deleted_pearl_back(
    tmp_path, monkeypatch, llm
):
    """Its session goes on here, and its own folder still has the text."""
    async with host_and_worker(tmp_path, monkeypatch) as one, pearl_pages(one) as http:
        made = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="far"), on_node="w1"
        )
        session, far = made.session_id, made.creatures[0]["creature_id"]
        for title in ("Old", "Kept"):
            await one.service.make_pearl(far, kind="doc", title=title, content=title)
        await wait_until(lambda: texts(one.sessions / "mirror") == {"Old", "Kept"})
        await one.leave()
        alone = one.engine.get_creature(far)
        await alone.agent.run("said alone")
        await LocalTerrariumService(one.engine).make_pearl(
            far, kind="doc", title="Alone", content="Alone"
        )
        asked = {"pwd": str(tmp_path)}
        resumed = await http.post(f"/api/sessions/{session}/resume", json=asked)
        assert resumed.status_code == 200, resumed.text
        (creature,) = one.node.engine.list_creatures()
        store = creature.agent.session_store
        found = await one.service.list_pearls(creature.creature_id)
        (old,) = [one for one in found["pearls"] if one["title"] == "Old"]
        gone = await http.delete(f"/api/pearls/{session}/far/{old['pearl_id']}")
        assert gone.json()["node_waits"]
        assert texts(store.artifacts_dir) == {"Kept"}

        # The other machine deletes it only after its part is in the session.
        call, brought = one.service.node_call, asyncio.Event()

        async def later(op, *args, **kwargs):
            if op == "sessions.delete_pearl_copies":
                await brought.wait()
            return await call(op, *args, **kwargs)

        monkeypatch.setattr(one.service, "node_call", later)
        await one.come_back()
        await wait_until(
            lambda: "said alone" in _text(store.get_events("far")), timeout=20
        )
        assert texts(store.artifacts_dir) == {"Kept", "Alone"}
        brought.set()


@pytest.mark.parametrize("file", ["present", "without the note", "version 3", "fork"])
async def test_a_deletion_nobody_told_of_is_told_at_the_next_start(tmp_path, llm, file):
    """The session ended between the record of a deletion and the word about it."""
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    service = LocalTerrariumService(engine)
    creature = await engine.add_creature(AgentConfig(name="alice"))
    path = Path(creature.agent.session_store.path)
    ids = {}
    for title in ("Old", "Kept"):
        made = await service.make_pearl(
            creature.creature_id, kind="doc", title=title, content=f"# {title}"
        )
        ids[title] = made["pearl_id"]
    before = creature.agent.session_store.global_max_event_id
    await service.delete_pearl(creature.creature_id, pearl_id=ids["Old"])
    await engine.shutdown()
    with closing(SessionStore(path)) as saved:
        drop_slips(saved, "alice", ids["Old"], NOTED_BY)
        if file in ("without the note", "version 3"):
            saved.forget_pearls_by_others()
        if file == "version 3":
            saved.meta["format_version"] = 3
        if file == "fork":
            path = tmp_path / "sessions" / "fork.kohakutr"
            saved.fork(str(path), at_event_id=before).close()

    engine = await Terrarium.resume(str(path), pwd=str(tmp_path))
    (creature,) = engine.list_creatures()
    assert ids["Old"] in creature.agent.waiting_slip("canvas", ids["Old"]).text
    assert creature.agent.waiting_slip("canvas", ids["Kept"]) is None
    assert creature.agent.session_store.pearls_by_others() is True
    await engine.shutdown()


@pytest.mark.parametrize("deleter", ["alice", "bob"])
async def test_joined_sessions_keep_the_text_that_one_of_them_deleted(
    tmp_path, llm, deleter
):
    """Both creatures have a pearl of the same text, so of the same file name."""
    engine = Terrarium(session_dir=str(tmp_path))
    service = LocalTerrariumService(engine)
    same = {"kind": "doc", "title": "Plan", "content": "# Same"}
    ids = {}
    for name in ("alice", "bob"):
        creature = await engine.add_creature(AgentConfig(name=name))
        made = await service.make_pearl(creature.creature_id, **same)
        ids[name] = creature.creature_id, made["pearl_id"]
    await service.delete_pearl(ids[deleter][0], pearl_id=ids[deleter][1])
    alice, bob = (engine.get_creature(one) for one, _ in ids.values())
    await engine.connect(alice, bob, channel="talk")
    ((keeper, pearl_id),) = [ids[name] for name in ids if name != deleter]
    (pearl,) = (await service.list_pearls(keeper))["pearls"]
    version = pearl["versions"][0]["version_id"]
    read = await service.read_pearl_version(
        keeper, pearl_id=pearl_id, version_id=version
    )
    assert read["text"] == "# Same"
    assert (await service.list_pearls(ids[deleter][0]))["pearls"] == []
    await engine.shutdown()


async def test_a_file_on_its_way_leaves_nothing_of_a_deleted_session(
    tmp_path, monkeypatch
):
    """A piece of it is being written while the session and its pictures go."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        made = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="far"), on_node="w1"
        )
        session, far = made.session_id, made.creatures[0]["creature_id"]
        folder = one.sessions / "mirror" / f"{session}.artifacts"
        writes, is_gone, written = (threading.Event() for _ in range(3))
        write = receive._write

        def slow_write(*args):
            writes.set()
            is_gone.wait(0.5)
            write(*args)
            written.set()

        monkeypatch.setattr(receive, "_write", slow_write)
        await one.service.make_pearl(far, kind="doc", title="Old", content="# Old")
        await wait_until(writes.is_set)
        await lifecycle.stop_session(one.service, session)
        done, waiting = await delete_session(
            one.service, session, one.sessions, artifacts=True
        )
        is_gone.set()
        assert ([path.name for path in done.files], waiting) == (
            [f"{session}.kohakutr"],
            [],
        )
        await wait_until(written.is_set)
        assert not folder.exists()


async def test_what_is_kept_here_is_read_on_the_branch_it_shows(tmp_path, monkeypatch):
    """What a machine recorded alone becomes a branch of the copy during the read."""
    path = tmp_path / "s.kohakutr"
    store = SessionStore(path)
    store.meta["agents"] = ["far"]

    def keep(title: str, branch: int) -> None:
        name = store.write_artifact(f"pearls/{title}.md", b"text").name
        file = f"pearls/{name}"
        version = new_version(title, "doc", title, file, media_type="text/markdown")
        where = {"turn_index": 1, "branch_id": branch}
        store.append_event("far", "user_message", {"content": title}, **where)
        store.append_event("far", "pearl_version", version, **where)

    keep("Shown", 1)
    store.checkpoint()
    read_view = kept_copy.load_persisted_branch_view

    def view_then_branch(*args):
        view = read_view(*args)
        monkeypatch.setattr(kept_copy, "load_persisted_branch_view", read_view)
        persist_branch_view(store, "far", {1: 1})
        keep("Alone", 2)
        store.checkpoint()
        return view

    monkeypatch.setattr(kept_copy, "load_persisted_branch_view", view_then_branch)
    copy = kept_copy.KeptCopy(path, "w1", "s", "far", "far")
    listed = await copy.list_pearls()
    store.close()
    for found in (listed["pearls"], pearls_of_file(path)):
        assert [pearl["title"] for pearl in found] == ["Shown"]
