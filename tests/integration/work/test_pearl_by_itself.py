"""One pearl used by itself: read, changed and followed while its session is closed.

What the user changes there is in the session when that is resumed, and its creature
reads of it with the next message.
"""

import asyncio
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api import deps
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.caller.session_folders import SessionFolders
from kohakuterrarium.api.ws import changes
from kohakuterrarium.bootstrap import agent_init, llm as bootstrap_llm
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.artifact_sync.names import folder_files
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.lock import (
    acquire_writer_lock,
    release_writer_lock,
)
from kohakuterrarium.studio.persistence.resume.one_at_a_time import FileResumes
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.pearls import changing
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.terrarium.creature import pearls as creature_pearls
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.creatures.pearl_pages import pearl_pages
from tests.helpers.sessions.session_formats import store_whole
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)

CREATURE = """\
name: alice
system_prompt: "You help."
input:
  type: none
output:
  type: stdout
"""


@pytest.fixture
def llm(monkeypatch):
    made = ScriptedLLM(["Fine."] * 20)
    for module in (bootstrap_llm, agent_init):
        monkeypatch.setattr(module, "create_llm_provider", lambda *_a, **_k: made)
    return made


@pytest.fixture
def client(monkeypatch, tmp_path, llm):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    deps.set_service(LocalTerrariumService(Terrarium(session_dir=str(sessions))))
    with TestClient(create_app()) as client:
        yield client
    deps.set_service(None)


class Session:
    """A session of alice with the document Plan and the page Clock."""

    def __init__(self, client: TestClient, tmp_path: Path) -> None:
        folder = tmp_path / "alice"
        folder.mkdir()
        (folder / "config.yaml").write_text(CREATURE, encoding="utf-8")
        asked = {"config_path": str(folder), "pwd": str(tmp_path)}
        made = client.post("/api/sessions/active/agents", json=asked).json()
        self.client, self.live = client, made["session_id"]
        self.base = f"/api/sessions/{self.live}/creatures/{made['agent_id']}"
        self.say("hello")
        self.ids = {}
        for kind, title, text in (
            ("doc", "Plan", "# Plan"),
            ("page", "Clock", "<p>noon</p>"),
        ):
            pearl = {"kind": kind, "title": title, "content": text}
            pearl = client.post(f"{self.base}/pearls", json=pearl).json()
            self.ids[title] = pearl["pearl_id"]
        self.say("go on")
        found = client.get("/api/pearls", params={"refresh": True}).json()["pearls"]
        self.name = found[0]["session"]
        self.file = SessionFolders(tmp_path / "sessions").find(self.name)

    def say(self, text: str) -> None:
        answer = self.client.post(f"{self.base}/chat", json={"message": text})
        assert answer.status_code == 200, answer.text

    def close(self) -> None:
        answer = self.client.delete(f"/api/sessions/active/{self.live}")
        assert answer.status_code == 200, answer.text

    def resume(self) -> None:
        answer = self.client.post(f"/api/sessions/{self.name}/resume")
        assert answer.status_code == 200, answer.text
        self.live = answer.json()["instance_id"]
        listed = self.client.get(f"/api/sessions/{self.live}/pearls").json()
        (creature,) = listed["creatures"]
        self.base = f"/api/sessions/{self.live}/creatures/{creature}"

    def at(self, title: str) -> str:
        """The address of a pearl by itself."""
        return f"/api/pearls/{self.name}/alice/{self.ids[title]}"

    def read(self, title: str) -> dict:
        answer = self.client.get(self.at(title))
        assert answer.status_code == 200, answer.text
        return answer.json()

    def newest(self, title: str) -> dict:
        """The latest version of a pearl with its text."""
        version = self.read(title)["pearl"]["versions"][-1]
        address = f"{self.at(title)}/versions/{version['version_id']}"
        return self.client.get(address).json() | version

    def save(self, name: str, **change):
        based_on = self.newest(name)["version_id"]
        body = {"based_on": based_on, **change}
        return self.client.post(f"{self.at(name)}/versions", json=body)

    def in_chat(self, title: str) -> dict:
        """The pearl as the running session shows it."""
        listed = self.client.get(f"{self.base}/pearls").json()["pearls"]
        return next(one for one in listed if one["pearl_id"] == self.ids[title])

    def drawn(self) -> str:
        """The title of the page on its card in the chat."""
        events = self.client.get(f"{self.base}/history").json()["events"]
        changed = [one for one in events if one["type"] == "widget_update"]
        return changed[-1]["patch"]["title"]


@pytest.mark.parametrize("version", [2, 3, 4])
def test_a_pearl_changed_while_its_session_is_closed_is_so_when_it_goes_on(
    client, llm, tmp_path, version
):
    session = Session(client, tmp_path)
    here = session.read("Plan")
    assert here["running"]["session"] == session.live
    assert (here["creature"], here["away"]) == ("alice", False)
    assert (here["session"]["name"], here["session"]["agents"]) == (
        session.name,
        ["alice"],
    )
    session.close()
    if version < 4:
        store_whole(session.file, version)

    # Read and changed, it starts nothing.
    assert session.read("Plan")["running"] is None
    first = session.newest("Plan")
    assert (first["text"], first["number"]) == ("# Plan", 1)
    assert session.save("Plan", content="# Plan\n\nWater the fern").status_code == 200
    late = {"based_on": first["version_id"], "content": "# Other"}
    assert client.post(f"{session.at('Plan')}/versions", json=late).status_code == 409
    assert session.save("Clock", content="<p>dusk</p>", title="Dusk").status_code == 200
    kept = client.post(f"{session.at('Clock')}/state", json={"state": {"tab": 2}})
    assert kept.status_code == 200, kept.text
    clock = session.newest("Clock")
    assert (clock["html"], clock["title"]) == ("<p>dusk</p>", "Dusk")
    assert (clock["number"], clock["made_by"]) == (2, "user")
    assert session.read("Clock")["state"] == {"tab": 2}
    asked = client.post(f"{session.at('Clock')}/messages", json={"name": "tick"})
    assert asked.status_code == 400
    running = client.get("/api/sessions/active").json()
    assert running == []

    # Resumed, the session has it, and the creature reads of both once.
    session.resume()
    assert [v["number"] for v in session.in_chat("Plan")["versions"]] == [1, 2]
    assert (session.in_chat("Clock")["title"], session.drawn()) == ("Dusk", "Dusk")
    assert session.read("Clock")["state"] == {"tab": 2}
    session.say("what now")
    read = str(llm.call_log[-1])
    assert read.count("Water the fern") == 1
    assert read.count(session.ids["Clock"]) >= 1

    # While it runs, the same addresses reach the running creature.
    first = session.read("Plan")["pearl"]["versions"][0]["version_id"]
    again = f"{session.at('Plan')}/versions/{first}/restore"
    assert client.post(again).status_code == 200
    assert session.in_chat("Plan")["versions"][-1]["change"]["kind"] == "restored"
    assert session.newest("Plan")["text"] == "# Plan"
    told = client.post(f"{session.at('Clock')}/messages", json={"name": "tick"})
    assert told.json() == {"status": "accepted"}

    # A pearl and a session that are gone say so.
    session.close()
    assert client.delete(session.at("Plan")).status_code == 200
    assert client.get(session.at("Plan")).status_code == 404
    assert session.client.get("/api/pearls/nowhere/alice/x").status_code == 404


@pytest.mark.parametrize("ends", ["once the user has the answer", "before the note"])
def test_what_the_user_saved_outlives_a_kt_that_is_killed(
    client, llm, tmp_path, monkeypatch, ends
):
    session = Session(client, tmp_path)
    left = tmp_path / "left.kohakutr"
    tell_change = creature_pearls.tell_change

    def kill() -> None:
        """Keep what is on the disk now."""
        with (
            closing(sqlite3.connect(session.file)) as source,
            closing(sqlite3.connect(left)) as target,
        ):
            source.backup(target)

    async def killed_there(*args):
        kill()
        await tell_change(*args)

    if ends == "before the note":
        monkeypatch.setattr(creature_pearls, "tell_change", killed_there)
        assert session.save("Plan", content="# Water the fern").status_code == 200
    else:
        kept = client.post(f"{session.at('Clock')}/state", json={"state": {"tab": 2}})
        assert kept.status_code == 200, kept.text
        assert session.save("Plan", content="# Water the fern").status_code == 200
        kill()
    monkeypatch.setattr(creature_pearls, "tell_change", tell_change)
    session.close()
    left.replace(session.file)

    session.resume()
    assert session.newest("Plan")["text"] == "# Water the fern"
    assert len(session.in_chat("Plan")["versions"]) == 2
    if ends != "before the note":
        assert session.read("Clock")["state"] == {"tab": 2}
    for _ in range(2):
        session.say("what now")
        assert str(llm.call_log[-1]).count("# Water the fern") == 1


def test_a_change_whose_session_ends_before_the_creature_hears_is_told_when_it_goes_on(
    client, llm, tmp_path, monkeypatch
):
    session = Session(client, tmp_path)
    assert session.save("Plan", content="# Plan\n\nWater the fern").status_code == 200
    session.say("what now")
    assert str(llm.call_log[-1]).count("version 1 -> version 2") == 1

    async def cut_off(*_args):
        raise ConnectionError("the session is ending")

    with monkeypatch.context() as ending:
        ending.setattr(creature_pearls, "tell_change", cut_off)
        for change in (
            ("Plan", {"content": "# Plan\n\nFeed the newt"}),
            ("Clock", {"title": "Dusk"}),
        ):
            with pytest.raises(ConnectionError):
                session.save(change[0], **change[1])
    session.close()
    # It reads of each once, from what it knew, however often the session goes on.
    for _ in range(2):
        session.resume()
        session.say("and now")
        read = str(llm.call_log[-1])
        assert read.count("version 1 -> version 2") == 1
        assert read.count("version 2 -> version 3") == 1
        assert read.count("Feed the newt") == 1
        assert read.count('renamed from "Clock"') == 1
        session.close()


def test_a_resume_that_starts_during_a_save_waits_for_it(client, tmp_path, monkeypatch):
    session = Session(client, tmp_path)
    session.close()
    writes, go_on, order = threading.Event(), threading.Event(), []
    change, turn = changing.change_saved_pearl, FileResumes.turn

    def slow_change(*args):
        writes.set()
        assert go_on.wait(20)
        done = change(*args)
        order.append("saved")
        return done

    def asked_turn(self, tell):
        if writes.is_set():
            go_on.set()
        return turn(self, tell)

    monkeypatch.setattr(changing, "change_saved_pearl", slow_change)
    monkeypatch.setattr(FileResumes, "turn", asked_turn)
    with ThreadPoolExecutor(1) as pool:
        saving = pool.submit(session.save, "Plan", content="# Later")
        assert writes.wait(20)
        session.resume()
        order.append("resumed")
        assert saving.result().status_code == 200
    assert order == ["saved", "resumed"]
    assert len(session.in_chat("Plan")["versions"]) == 2


def test_a_pearl_page_hears_of_every_change_and_of_a_file_in_use(
    client, tmp_path, monkeypatch
):
    monkeypatch.setattr(changes, "BEAT_SECONDS", 0.05)
    session = Session(client, tmp_path)
    watched = "pearl:" + session.at("Plan").removeprefix("/api/pearls/")
    with client.websocket_connect("/ws/changes") as line:
        line.send_json({"watch": [watched, "pearls"]})

        def hears(said: str) -> None:
            """Wait until this was said of both, the pearl and the list of all pearls."""
            left = {watched, "pearls"}
            while left:
                frame = line.receive_json()
                if frame["type"] == said:
                    left -= set(frame["kinds"])

        hears("watching")
        assert session.save("Plan", content="# By another").status_code == 200
        hears("changed")
        session.close()
        while watched not in line.receive_json().get("kinds", ()):
            pass
        assert session.save("Plan", content="# Closed").status_code == 200
        hears("changed")
    # Another program has the session open.
    lock = acquire_writer_lock(str(session.file))
    try:
        assert session.newest("Plan")["text"] == "# Closed"
        assert session.save("Plan", content="# Held").status_code == 423
        assert client.delete(session.at("Clock")).status_code == 423
    finally:
        release_writer_lock(lock)
    assert session.save("Plan", content="# Free").status_code == 200


async def test_a_pearl_of_a_closed_session_is_changed_on_the_machine_that_has_it(
    tmp_path, monkeypatch
):
    async with host_and_worker(tmp_path, monkeypatch) as one, pearl_pages(one) as http:
        there = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="far"), on_node="w1"
        )
        cid = there.creatures[0]["creature_id"]
        made = await one.service.make_pearl(
            cid, kind="doc", title="Plan", content="# Plan"
        )
        path = Path(one.engine.get_creature(cid).agent.session_store.path)
        near = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="near")
        )
        lead = near.creatures[0]["creature_id"]
        await one.service.connect(lead, cid, channel="talk")

        async def seen_beside_the_chat(creature: str) -> str:
            """Where the team's session says that the pearls of a member are."""
            asked = f"/api/sessions/{near.session_id}/creatures/{creature}/pearls"
            names = (await http.get(f"{asked}/saved-as")).json()
            return f"/api/pearls/{names['session']}/{names['creature']}"

        own = await one.service.make_pearl(
            lead, kind="doc", title="Own", content="# Own"
        )
        beside = f"{await seen_beside_the_chat(lead)}/{own['pearl_id']}"
        assert (await http.get(beside)).json()["pearl"]["title"] == "Own"
        at = f"{await seen_beside_the_chat(cid)}/{made['pearl_id']}"

        async def newest() -> tuple[str, str]:
            """The latest version here: its id and its text."""
            version = (await http.get(at)).json()["pearl"]["versions"][-1]
            text = await http.get(f"{at}/versions/{version['version_id']}")
            return version["version_id"], text.json()["text"]

        async def save(text: str) -> int:
            body = {"based_on": (await newest())[0], "content": text}
            return (await http.post(f"{at}/versions", json=body)).status_code

        assert await save("# While it runs") == 200
        await wait_until_text(newest, "# While it runs")
        await lifecycle.stop_session(one.service, there.session_id)
        assert await save("# While it is closed") == 200
        await wait_until_text(newest, "# While it is closed")
        with closing(SessionStore.open_readonly(path)) as store:
            saved = store.get_events("far")
        assert [e["type"] for e in saved].count("pearl_version") == 3

        def has_come() -> bool:
            """Whether the text itself, which follows its record, is here too."""
            folders = one.sessions.rglob("*.artifacts")
            files = [
                each / name for each in folders for name in folder_files(each, None)
            ]
            return b"# While it is closed" in [file.read_bytes() for file in files]

        await wait_until(has_come, timeout=10)
        await one.leave()
        shown = (await http.get(at)).json()
        assert (shown["away"], shown["machine"]) == (True, "w1")
        await http.get("/api/pearls", params={"refresh": True})
        shown = (await http.get(at)).json()
        assert shown["session"]["agents"] == ["far"]
        assert (await newest())[1] == "# While it is closed"
        assert await save("# While it is away") == 503
        await one.come_back()
        assert await save("# Back") == 200
        await wait_until_text(newest, "# Back")


async def wait_until_text(newest, text: str) -> None:
    async with asyncio.timeout(10):
        while (await newest())[1] != text:
            await asyncio.sleep(0.02)
