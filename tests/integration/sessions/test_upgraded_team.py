"""A team that an older KT saved goes on in the new format and changes then."""

import asyncio
import errno
import sqlite3
import threading
from contextlib import closing
from pathlib import Path

import numpy as np
import pytest

import kohakuterrarium.session.store.fork as store_fork
from kohakuterrarium.builtins.user_commands.fork import ForkCommand
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.search.models.embedding import BaseEmbedder
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.session.store.records.conversation.lines import Lines
from kohakuterrarium.session.vault.held import writes
from kohakuterrarium.studio import Studio
from kohakuterrarium.studio.persistence.viewer.views import read_view
from kohakuterrarium.studio.persistence.store import disk_usage
from kohakuterrarium.studio.sessions.cluster.fork_team import fork_session
from kohakuterrarium.studio.sessions.search import build, search
from kohakuterrarium.studio.sessions.search.search import search_session_history
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from tests.helpers.sessions.session_formats import store_whole
from tests.unit.session.search.former_index import write_former_index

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
        service = LocalTerrariumService(engine)
        await service.send_channel_message(graph, "talk", "to all of you")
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
        [heard] = studio.persistence.history(path, "ch:talk")["events"]
        assert (heard["channel"], heard["content"]) == ("talk", "to all of you")
    assert old.read_bytes() == saved


def _without_rows(path, version):
    """The closed session as an earlier KT left it, of format 4 with its log alone."""
    if version < FORMAT_VERSION:
        store_whole(path, version=version)
        return
    with closing(SessionStore(path)) as store:
        store.lines.remove("alice")


def _asked(creature):
    messages = creature.agent.controller.conversation.get_messages()
    return [one.content for one in messages if one.role == "user"]


@pytest.mark.parametrize("version", [2, 3, 4])
async def test_a_conversation_larger_than_a_table_keeps_in_memory_goes_on(
    tmp_path, monkeypatch, version
):
    folder = tmp_path / "sessions"
    folder.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))
    said = [f"{number} " + "word " * 4000 for number in range(24)]
    async with Terrarium(session_dir=str(folder), pwd=str(tmp_path)) as engine:
        alice = await engine.add_creature(
            _config("alice", tmp_path), creature_id="alice"
        )
        for words in said:
            await alice.agent.run(words)
    old = folder / "alice.kohakutr"
    _without_rows(old, version)
    monkeypatch.setattr(writes, "KEPT_BYTES", 200_000)

    # The computer ends the first attempts in the middle.
    add, sizes = Lines.add, []

    def ends(lines, agent, row):
        if len(row.path) == 20:
            raise OSError(errno.ENOSPC, "no space")
        return add(lines, agent, row)

    with monkeypatch.context() as patch:
        patch.setattr(Lines, "add", ends)
        for _ in range(3):
            async with Terrarium(session_dir=str(folder)) as engine:
                with pytest.raises((OSError, RuntimeError), match="no space"):
                    await engine.adopt_session(old)
            with closing(SessionStore.open_readonly(old)) as store:
                assert not store.lines.last("alice"), "half a conversation"
            sizes.append(sum(file.stat().st_size for file in folder.iterdir()))
    assert sizes[-1] < sizes[0] + 100_000, "each attempt leaves its rows"

    for words in ("said after", "and again"):
        async with Terrarium(session_dir=str(folder), pwd=str(tmp_path)) as engine:
            await engine.adopt_session(old)
            alice = engine.get_creature("alice")
            assert _asked(alice) == said
            await alice.agent.run(words)
            said.append(words)
            now = engine._session_stores[alice.graph_id].path

    async with Studio() as studio:
        with closing(SessionStore.open_readonly(now)) as store:
            [end] = [
                event["event_id"]
                for event in store.get_events("alice")
                if event["type"] == "processing_end" and event["turn_index"] == 22
            ]
        fork = await studio.persistence.fork(now, at_event_id=end, name="branch")
    async with Terrarium(session_dir=str(folder), pwd=str(tmp_path)) as engine:
        await engine.adopt_session(fork["path"])
        assert _asked(engine.list_creatures()[0]) == said[:22]


async def _typed_fork(service, creature, path):
    context = UserCommandContext(agent=creature.agent)
    done = await ForkCommand().execute("--name branch", context)
    assert done.error is None
    return done.output.splitlines()[0].split(" → ")[1]


async def _fork_of_the_page(service, creature, path):
    return (await fork_session(service, path.stem, path, at_turn=1))["path"]


@pytest.mark.parametrize("fork", [_typed_fork, _fork_of_the_page])
async def test_a_team_goes_on_while_it_is_forked(tmp_path, monkeypatch, fork):
    folder = tmp_path / "sessions"
    folder.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))
    begun, went_on = threading.Event(), threading.Event()
    copy_events, waited = store_fork._copy_events, []

    def in_the_middle(*args):
        begun.set()
        waited.append(went_on.wait(30))
        return copy_events(*args)

    monkeypatch.setattr(store_fork, "_copy_events", in_the_middle)
    async with Terrarium(session_dir=str(folder), pwd=str(tmp_path)) as engine:
        for name in ("alice", "bob"):
            await engine.add_creature(_config(name, tmp_path), creature_id=name)
        await engine.connect("alice", "bob", channel="talk")
        alice, bob = (engine.get_creature(name) for name in ("alice", "bob"))
        await alice.agent.run("said before")
        store = engine._session_stores[alice.graph_id]
        path = Path(store.path)
        forking = asyncio.create_task(fork(LocalTerrariumService(engine), alice, path))
        await asyncio.to_thread(begun.wait, 20)
        for creature in (bob, alice):
            await creature.agent.run(f"{creature.name} goes on")
        await store.run(store.flush)
        went_on.set()
        made = await forking
        assert waited == [True], "the team stood still"

        with closing(SessionStore.open_readonly(made)) as child:
            assert "said before" in str(child.get_events("alice"))
            assert "goes on" not in str(child.get_all_events())
            about = child.load_meta()["lineage"]["fork"]
            assert about["parent_path"] == store.path
        [told] = store.load_meta()["forked_children"]
        assert told["path"] == made
        assert "bob goes on" in str(store.get_events("bob"))
    left = {file.name.split(".kohakutr")[0] for file in folder.iterdir()}
    assert not [name for name in left if name.endswith(".migrating")]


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
        assert not old.exists() and not list(folder.glob(".kt-search/*.search"))


class _PaidModel(BaseEmbedder):
    """Tells apart two texts by their letters, and keeps what it was paid for."""

    dimensions = 26
    model_name = identity = "paid"

    def __init__(self, asked):
        self.asked = asked

    def encode(self, texts):
        self.asked += texts
        rows = [[text.lower().count(chr(97 + i)) for i in range(26)] for text in texts]
        found = np.array(rows, dtype=np.float32) + 0.01
        return found / np.linalg.norm(found, axis=1, keepdims=True)


@pytest.mark.parametrize("paid_in", ["2.2", "the session", "now"])
async def test_paid_vectors_outlive_the_upgrade_and_stay_out_of_the_session(
    tmp_path, monkeypatch, paid_in
):
    folder = tmp_path / "sessions"
    folder.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))
    asked = []
    settings = {"provider": "api", "model": "paid"}

    def model(config):
        assert {key: config.get(key) for key in settings} == settings
        return _PaidModel(asked)

    for module in (build, search):
        monkeypatch.setattr(module, "create_embedder", model)

    async with Terrarium(session_dir=str(folder), pwd=str(tmp_path)) as engine:
        alice = await engine.add_creature(
            _config("alice", tmp_path), creature_id="alice"
        )
        await alice.agent.run("jazz quiz")
    old = folder / "alice.kohakutr"
    said = ["jazz quiz", "OK"]
    if paid_in != "now":
        store = SessionStore(old)
        store.state["embedding_config"] = settings
        if paid_in == "the session":
            inside = HistoryIndex(store.path, _PaidModel([]), store=store)
            inside.update("alice")
            inside.close()
        store.close(update_status=False)
    if paid_in == "2.2":
        vectors = dict(zip(said, _PaidModel([]).encode(said), strict=True))
        write_former_index(old, {"alice": said}, vectors=vectors)
    store_whole(old, version=3)
    saved = old.read_bytes()

    async with Studio() as studio:
        (row,) = studio.persistence.list(refresh=True)
        assert row["has_vector_index"] is (paid_in != "now")
        if paid_in == "now":
            build.build_index(old, **settings)
            assert "jazz quiz" in asked
            assert build.index_status(old)["model"] == "paid"
            (row,) = studio.persistence.list()
            assert row["has_vector_index"]
    assert old.read_bytes() == saved
    asked.clear()

    async with Terrarium(session_dir=str(folder), pwd=str(tmp_path)) as engine:
        await engine.adopt_session(old)
        alice = engine.get_creature("alice")
        await alice.agent.run("a later word")
        now = alice.agent.session_store.path
        found = await search_session_history(
            now, q="zzz jjj qqq", mode="semantic", engine=engine
        )
        assert found["results"][0]["content"] == "jazz quiz"
    found = await search_session_history(now, q="later word", mode="semantic")
    assert found["results"][0]["content"] == "a later word"
    # Only what is new was asked of the model, and each text once.
    assert "jazz quiz" not in asked
    assert asked.count("a later word") == 1
    if paid_in != "the session":
        with closing(sqlite3.connect(now)) as db:
            tables = {name for (name,) in db.execute("SELECT name FROM sqlite_master")}
        assert not {"memory_fts", "history_blocks", "history_vectors"} & tables

    usage = disk_usage(folder)
    files = [file for file in folder.rglob("*") if file.is_file()]
    assert usage["total_bytes"] == sum(file.stat().st_size for file in files)
    assert usage["old_bytes"] >= len(saved)
    assert usage["count"] == 1
    index = [file for file in files if ".kt-" in str(file.relative_to(folder))]
    assert usage["search_bytes"] == sum(file.stat().st_size for file in index) > 0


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
    store.conversation.delete_whole("alice")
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
