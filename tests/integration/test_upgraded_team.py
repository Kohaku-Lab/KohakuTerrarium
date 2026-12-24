"""A team that an older KT saved goes on in the new format and changes then."""

import pytest

from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.studio import Studio
from kohakuterrarium.studio.persistence.viewer.views import read_view
from kohakuterrarium.studio.sessions.search.search import search_session_history
from kohakuterrarium.terrarium import Terrarium
from tests.helpers.session_formats import store_whole

pytestmark = pytest.mark.timeout(60)


def _config(name, folder):
    return AgentConfig(
        name=name,
        system_prompt=f"You are {name}.",
        agent_path=folder,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
    )


@pytest.mark.parametrize("change", ["join", "divide"])
async def test_a_team_changes_after_the_upgrade(tmp_path, monkeypatch, change):
    folder = tmp_path / "sessions"
    folder.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))
    async with Terrarium(session_dir=str(folder), pwd=str(tmp_path)) as engine:
        for name in ("alice", "bob"):
            await engine.add_creature(_config(name, tmp_path), creature_id=name)
        await engine.connect("alice", "bob", channel="talk")
        alice = engine.get_creature("alice")
        await alice.agent.run("said before")
        graph = alice.graph_id
    old = folder / f"{graph}.kohakutr"
    store_whole(old, version=3)
    saved = old.read_bytes()

    async with Terrarium(session_dir=str(folder), pwd=str(tmp_path)) as engine:
        assert await engine.adopt_session(old) == graph
        if change == "join":
            await engine.add_creature(_config("carol", tmp_path), creature_id="carol")
            await engine.connect("alice", "carol", channel="more")
        else:
            await engine.disconnect("alice", "bob", channel="talk")
        alice = engine.get_creature("alice")
        await alice.agent.run("said after")
        now = alice.graph_id

    # The session is where the list opens it, once, and the older file is as it was.
    async with Studio() as studio:
        rows = studio.persistence.list(refresh=True)
        assert [row["name"] for row in rows].count(now) == 1
        path = studio.persistence.resolve_path(now)
        said = str(studio.persistence.history(path, "alice"))
        assert "said before" in said and "said after" in said
    assert old.read_bytes() == saved


@pytest.mark.parametrize("version", [2, 3, 4])
async def test_searching_and_forking_leave_the_file_as_it_was(
    tmp_path, monkeypatch, version
):
    folder = tmp_path / "sessions"
    folder.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))
    async with Terrarium(session_dir=str(folder), pwd=str(tmp_path)) as engine:
        alice = await engine.add_creature(
            _config("alice", tmp_path), creature_id="alice"
        )
        await alice.agent.run("said before")
    old = folder / "alice.kohakutr"
    if version < FORMAT_VERSION:
        store_whole(old, version=version)
    saved = old.read_bytes()

    def index():
        [file] = folder.rglob("*.search")
        return file.read_bytes()

    first = await search_session_history(old, q="before", mode="fts")
    assert [hit["content"] for hit in first["results"]] == ["said before"]
    made = index()
    assert await search_session_history(old, q="before", mode="fts") == first
    # The second time nothing was left to work out.
    assert index() == made
    assert old.read_bytes() == saved

    async with Studio() as studio:
        last = studio.persistence.history(old, "alice")["events"][-1]["event_id"]
        fork = await studio.persistence.fork(old, at_event_id=last, name="branch")
        assert "said before" in str(studio.persistence.history(fork["path"], "alice"))
        if version < FORMAT_VERSION:
            assert old.read_bytes() == saved
        # The session tells of its fork all the same.
        rows = {r["name"]: r for r in studio.persistence.list(refresh=True)}
        assert rows["alice"]["forked_children"] == [fork["session_id"]]
        edges = read_view(old, "tree", {})["edges"]
        assert fork["session_id"] in [edge["to"] for edge in edges]

        # Another session of that name finds nothing of this one.
        old.unlink()
        other = SessionStore(old)
        other.init_meta("alice", "agent", "", str(tmp_path), ["bob"])
        other.append_event("bob", "user_input", {"content": "never before"})
        other.close()
        found = await search_session_history(old, q="before", mode="fts")
        assert [hit["content"] for hit in found["results"]] == ["never before"]

        studio.persistence.delete("alice")
        assert not old.exists() and not list(folder.rglob("*.search"))


async def test_a_fork_of_a_renamed_session_keeps_its_history(tmp_path, monkeypatch):
    """KT 2 forked without the saved conversation; the records had the former name."""
    folder = tmp_path / "sessions"
    folder.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))
    async with Terrarium(session_dir=str(folder), pwd=str(tmp_path)) as engine:
        for name in ("alice", "bob"):
            await engine.add_creature(_config(name, tmp_path), creature_id=name)
        await engine.connect("alice", "bob", channel="talk")
        alice = engine.get_creature("alice")
        await alice.agent.run("said before")
        graph = alice.graph_id
    old = folder / f"{graph}.kohakutr"
    store_whole(old, version=2)
    store = SessionStore(old)
    manifest = store.meta["live_graph_manifest"]
    (renamed,) = [c for c in manifest["creatures"] if c["name"] == "alice"]
    renamed["name"] = "The new name"
    store.meta["live_graph_manifest"] = manifest
    store.meta["lineage"] = {"fork": {"parent_session_id": "p", "fork_point": 9}}
    del store.conversation["alice"]
    store.close(update_status=False)
    saved = old.read_bytes()

    async with Studio() as studio:
        (row,) = studio.persistence.list(refresh=True)
        assert row["turn_count"] == 1
        assert "said before" in str(studio.persistence.history(old, "alice"))
    # To look at it leaves the file to the older KT as it was.
    assert old.read_bytes() == saved
    async with Terrarium(session_dir=str(folder), pwd=str(tmp_path)) as engine:
        await engine.adopt_session(old)
        controller = engine.get_creature("alice").agent.controller
        assert "said before" in str(controller.conversation.to_messages())
