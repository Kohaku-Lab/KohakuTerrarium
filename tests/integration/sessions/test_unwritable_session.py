"""A session file that cannot be written for a while: nothing that is said gets lost."""

import asyncio
import errno
import io
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack, asynccontextmanager, closing, contextmanager
from functools import partial
from pathlib import Path

import pytest
from kohakutui import App

from kohakuterrarium import Terrarium
from kohakuterrarium.cli.kept_aside import tell_unsaved
from kohakuterrarium.terminal.ktui import KtuiConfig, KtuiShell
from kohakuterrarium.errors import ComputerRefusedError, SessionLockedError
from kohakuterrarium.laboratory.delivery.shelf import HOST_SHELF, MessageShelf
from kohakuterrarium.session.search.async_search import live_history_for_store
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.attach.event_stream import StreamOutput
from kohakuterrarium.studio.persistence.kept_aside import bring_back_kept
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
    push_index_update,
)
from kohakuterrarium.terrarium.creature.kept_inputs import inject_typed
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.utils.file.computer import HELD
from tests.helpers.sessions.live_copy import copy_of_live
from tests.helpers.system.links import link_folder
from tests.helpers.system.drive_away import drive_away, errors_as_text
from tests.helpers.system.other_process import run_elsewhere
from tests.helpers.waiting import finish_within, wait_until

HOLD = """
import sqlite3, sys
db = sqlite3.connect(sys.argv[1], isolation_level=None)
db.execute("BEGIN IMMEDIATE")
print("held", flush=True)
sys.stdin.read()
"""

TABLES = """
import sqlite3, sys
db = sqlite3.connect(sys.argv[1], isolation_level=None)
rows = db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
names = [name for (name,) in rows if not name.startswith("sqlite_")]
"""
FILL = TABLES + """
for name in names:
    db.execute(
        f'CREATE TRIGGER "full_{name}" BEFORE INSERT ON "{name}" '
        "BEGIN SELECT RAISE(ABORT, 'database or disk is full'); END"
    )
db.close()
"""
EMPTY = TABLES + """
for name in names:
    db.execute(f'DROP TRIGGER "full_{name}"')
db.close()
"""


@pytest.fixture(autouse=True)
def _nothing_held_by_the_log():
    with errors_as_text():
        yield


@contextmanager
def _locked(path):
    """Another program has the file."""
    command = [sys.executable, "-c", HOLD, str(path)]
    pipes = {"stdin": subprocess.PIPE, "stdout": subprocess.PIPE}
    with subprocess.Popen(command, **pipes) as other:
        assert other.stdout.readline().strip() == b"held"
        yield "Another program is using"


@contextmanager
def _full(path):
    """No table of the file takes a row."""
    run_elsewhere(FILL, path)
    yield "disk is full"
    run_elsewhere(EMPTY, path)


def _alice(folder, output="none", name="alice"):
    config = folder / name
    config.mkdir()
    (config / "config.yaml").write_text(
        f"name: {name}\ncontroller:\n  tool_format: bracket\n"
        "system_prompt: Answer.\ninput:\n  type: none\n"
        f"output:\n  type: {output}\n"
    )
    return str(config)


async def _say(creature, words, within=40):
    turn = inject_typed(creature, words, "web")
    assert await finish_within(turn, f"the turn of {words!r}", within)


async def _notes(frames):
    """What the page is told about the file until it is written again."""
    sent = [{}]

    async def read():
        while sent[-1].get("activity_type") != "session_saved":
            sent.append(await frames.get())

    await finish_within(read(), "saving again", 40)
    notes = [f["note"] for f in sent if f.get("activity_type") == "file_note"]
    assert [note["kind"] for note in notes] == ["not_saved"]
    # Under a turn, a page that shows an older version of that turn would not tell them.
    told = [f for f in sent if f.get("activity_type") in ("file_note", "session_saved")]
    assert not any("turn_index" in frame or "branch_id" in frame for frame in told)
    return notes


def _unsaved(events):
    return [e["error"] for e in events if e["type"] == "file_note"]


def _said(events):
    texts = {"user_message": "content", "text_chunk": "content"}
    said = [e[texts[e["type"]]] for e in events if e["type"] in texts]
    return [one if isinstance(one, str) else one[0]["text"] for one in said]


def _on_disk(path):
    with closing(SessionStore.open_readonly(path)) as store:
        events = store.get_resumable_events("alice")
    assert _unsaved(events) == []
    return _said(events)


def _is_on_disk(path, words):
    return words in _on_disk(path)


@pytest.mark.parametrize("cannot_write", [_locked, _full])
@pytest.mark.parametrize("earlier", [["before"], []], ids=["later", "first"])
async def test_what_is_said_while_the_file_cannot_be_written_is_kept(
    tmp_path, cannot_write, earlier
):
    answers = ["one", "two", "three"]
    async with Terrarium(session_dir=tmp_path / "sessions") as engine:
        creature = await engine.add_creature(_alice(tmp_path), llm=ScriptedLLM(answers))
        frames = asyncio.Queue()
        page = StreamOutput("alice", frames, agent=creature.agent)
        creature.agent.output_router.add_secondary(page)
        path = engine._session_stores[creature.graph_id].path
        for words in earlier:
            await _say(creature, words)

        with cannot_write(path) as why:
            for words in ("meanwhile", "and again"):
                await _say(creature, words)
            asked = [*earlier, "meanwhile", "and again"]
            whole = [one for pair in zip(asked, answers) for one in pair]
            service = LocalTerrariumService(engine)
            history = await service.chat_history(creature.creature_id)
            assert _said(history["events"]) == whole
            page = await service.chat_history_page(creature.creature_id)
            assert not page["saving"]
            for events in (history["events"], page["events"]):
                [error] = _unsaved(events)
                assert why in error
            assert _on_disk(path) == whole[: 2 * len(earlier)]
        # Nobody says anything more, and then the process is killed.
        await wait_until(lambda: _on_disk(path) == whole, what="the rows on disk")
        [told] = await _notes(frames)
        assert why in told["error"] and path in told["error"]
        assert told["error"] not in told["said"].values()
        page = await service.chat_history_page(creature.creature_id)
        assert page["saving"] and _said(page["events"]) == whole
        assert _unsaved(page["events"]) == []
        killed = tmp_path / "killed"
        copy_of_live(tmp_path / "sessions", killed)

    async with Terrarium() as engine:
        await engine.adopt_session(str(killed / Path(path).name))
        [creature] = engine.list_creatures()
        messages = creature.agent.controller.conversation.get_messages()
        assert [m.content for m in messages if m.role != "system"] == whole


def _goal(creature):
    who = ActorRef("service", "ops")
    return CreateDriveRequest(
        kind="generic",
        title="a goal",
        scope_type="graph",
        scope_id=creature.graph_id,
        owner=who,
        owner_scope="service",
        created_by=who,
        spec={},
    )


async def _found(store, words):
    """Whether the search of the history finds ``words``."""
    live = await store.run(live_history_for_store, store)
    options = {"names": ["alice"], "config": None, "create_embedder": None}
    hits, _notice = await live.search(words, mode="fts", **options)
    return any(words in str(hit.content) for hit in hits)


@pytest.mark.timeout(180)
async def test_a_drive_that_goes_away_and_comes_back(tmp_path):
    folder = tmp_path / "sessions"
    answers = ["one", "two", "three", "four"]
    async with Terrarium(session_dir=folder) as engine:
        creature = await engine.add_creature(_alice(tmp_path), llm=ScriptedLLM(answers))
        frames = asyncio.Queue()
        page = StreamOutput("alice", frames, agent=creature.agent)
        creature.agent.output_router.add_secondary(page)
        store = engine._session_stores[creature.graph_id]
        path = Path(store.path)
        who, graph = ActorRef("service", "ops"), creature.graph_id
        goals = engine.drives.manager_for(graph)
        may = {"actor": who, "graph_id": graph, "is_privileged": True}
        await _say(creature, "before")
        first = await goals.create_drive(_goal(creature), **may)
        assert await _found(store, "before")
        index = await asyncio.to_thread(get_session_index_default, folder)
        assert index.get(path.name)
        shelf = MessageShelf(folder / HOST_SHELF)
        shelf.put("notes", {"words": "before"})
        store.write_artifact("before.txt", b"before")

        with drive_away(folder):
            # SQLite waits ten seconds for a file that is gone; nobody else does.
            for words in ("meanwhile", "and again"):
                await _say(creature, words, within=8)
            with pytest.raises(ComputerRefusedError) as refused:
                await asyncio.to_thread(get_session_index_default, folder)
            assert str(folder) in str(refused.value)
            put = asyncio.to_thread(shelf.put, "notes", {"words": "meanwhile"})
            await finish_within(put, "a note on the shelf", 30)
            with pytest.raises(ComputerRefusedError):
                store.write_artifact("later.txt", b"later")
        # Nobody says anything more, and then the process is killed.
        whole = [*("before", "one"), *("meanwhile", "two"), *("and again", "three")]
        await wait_until(lambda: store.unsaved_since is None, what="saving again")
        assert _on_disk(path) == whole
        [told] = await _notes(frames)
        assert str(path) in told["error"] and "drive" in told["error"]
        assert told["error"] not in told["said"].values()

        # Whatever else is kept beside the session goes on as well.
        assert (await goals.get_drive(first.drive_id)).title == "a goal"
        await goals.create_drive(_goal(creature), **may)
        assert await _found(store, "and again")
        await _say(creature, "after")
        assert _on_disk(path) == [*whole, "after", "four"]
        shelf.put("notes", {"words": "after"})
        kept = [one.message["words"] for one in shelf.everything("notes")]
        assert kept == ["before", "after"]
        shelf.close()
        assert store.write_artifact("after.txt", b"after").read_bytes() == b"after"
        index = await asyncio.to_thread(get_session_index_default, folder)
        await asyncio.to_thread(push_index_update, store, index)
        assert index.get(path.name)
        with pytest.raises(SessionLockedError):
            SessionStore(path, writer_lock=True)


@contextmanager
def _away(path):
    with drive_away(Path(path).parent):
        yield


@pytest.mark.timeout(180)
@pytest.mark.parametrize("cannot_write", [_locked, _full, _away])
@pytest.mark.parametrize("home_works", [True, False], ids=["home", "temporary"])
async def test_what_waits_when_kt_is_closed_is_there_at_the_next_start(
    tmp_path, monkeypatch, capsys, cannot_write, home_works
):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "temporary"))
    (tmp_path / "temporary").mkdir()
    answers, began = ["one", "two", "three", "four"], time.time() - 2
    with ExitStack() as trouble:
        async with Terrarium(session_dir=tmp_path / "sessions") as engine:
            creature = await engine.add_creature(
                _alice(tmp_path), llm=ScriptedLLM(answers)
            )
            path = Path(engine._session_stores[creature.graph_id].path)
            await _say(creature, "before")
            trouble.enter_context(cannot_write(path))
            for words in ("meanwhile", "and again"):
                await _say(creature, words)
            if not home_works:
                (tmp_path / "no folder").write_text("")
                no_home = tmp_path / "no folder" / "home"
                monkeypatch.setenv("KT_CONFIG_DIR", str(no_home))
        assert tell_unsaved(began)
        told = capsys.readouterr().out
        assert str(path) in told
        assert (str(tmp_path / "temporary") in told) is not home_works
        bring_back_kept()
    assert _on_disk(path) == ["before", "one"]
    (tmp_path / "no folder").unlink(missing_ok=True)

    bring_back_kept()
    whole = ["before", "one", "meanwhile", "two", "and again", "three"]
    assert _on_disk(path) == whole
    assert not tell_unsaved(began)
    async with Terrarium() as engine:
        await engine.adopt_session(str(path), llm=ScriptedLLM(["four"]))
        [creature] = engine.list_creatures()
        messages = creature.agent.controller.conversation.get_messages()
        assert [m.content for m in messages if m.role != "system"] == whole
        await _say(creature, "after")
    assert _on_disk(path) == [*whole, "after", "four"]


async def test_a_session_opened_before_kt_starts_has_what_was_kept_aside(tmp_path):
    """Also who left the team meanwhile, which is looked at before it is opened, and where
    the folder of KT has two names, as that of an Android app has."""
    (tmp_path / "data").mkdir()
    link_folder(tmp_path / "user", tmp_path / "data")
    with ExitStack() as trouble:
        async with Terrarium(session_dir=tmp_path / "user" / "sessions") as engine:
            alice = await engine.add_creature(
                _alice(tmp_path), llm=ScriptedLLM(["one", "two"])
            )
            bob = await engine.add_creature(
                _alice(tmp_path, name="bob"), graph=alice.graph_id, llm=ScriptedLLM([])
            )
            path = Path(engine._session_stores[alice.graph_id].path)
            await _say(alice, "before")
            trouble.enter_context(_full(path))
            await _say(alice, "meanwhile")
            await engine.remove_creature(bob)
    async with Terrarium() as engine:
        await engine.adopt_session(str(path), llm=ScriptedLLM([]))
        assert [one.name for one in engine.list_creatures()] == ["alice"]
    assert _on_disk(path) == ["before", "one", "meanwhile", "two"]


async def test_a_session_that_went_on_elsewhere_keeps_what_it_has(tmp_path):
    copy = tmp_path / "copy.kohakutr"
    async with Terrarium(session_dir=tmp_path / "sessions") as engine:
        creature = await engine.add_creature(
            _alice(tmp_path), llm=ScriptedLLM(["one", "two"])
        )
        path = Path(engine._session_stores[creature.graph_id].path)
        await _say(creature, "before")
    shutil.copy(path, copy)
    with ExitStack() as trouble:
        async with Terrarium() as engine:
            await engine.adopt_session(str(path), llm=ScriptedLLM(["two"]))
            [creature] = engine.list_creatures()
            trouble.enter_context(_full(path))
            await _say(creature, "meanwhile")
    # Another home, or a copy put back, went on from the same place.
    async with Terrarium() as engine:
        await engine.adopt_session(str(copy), llm=ScriptedLLM(["2", "3"]))
        [creature] = engine.list_creatures()
        for words in ("elsewhere", "and on"):
            await _say(creature, words)
    shutil.copy(copy, path)
    went_on = _on_disk(copy)
    bring_back_kept()
    assert _on_disk(path) == went_on
    assert "elsewhere" in went_on and "meanwhile" not in went_on


async def test_a_second_time_is_told_again(tmp_path):
    async with Terrarium(session_dir=tmp_path / "sessions") as engine:
        creature = await engine.add_creature(
            _alice(tmp_path), llm=ScriptedLLM(["one", "two"])
        )
        frames = asyncio.Queue()
        page = StreamOutput("alice", frames, agent=creature.agent)
        creature.agent.output_router.add_secondary(page)
        path = engine._session_stores[creature.graph_id].path
        service = LocalTerrariumService(engine)
        for words in ("the first time", "the second time"):
            with _full(path):
                await _say(creature, words)
                history = await service.chat_history(creature.creature_id)
                page_now = await service.chat_history_page(creature.creature_id)
                for events in (history["events"], page_now["events"]):
                    assert len(_unsaved(events)) == 1
            await wait_until(partial(_is_on_disk, path, words), what=words)
            await _notes(frames)


async def test_the_team_and_the_answers_change_while_the_disk_is_full(tmp_path):
    answers = ["one", "two", "three", "four"]
    async with Terrarium(session_dir=tmp_path / "sessions") as engine:
        creature = await engine.add_creature(_alice(tmp_path), llm=ScriptedLLM(answers))
        second = await engine.add_creature(
            _alice(tmp_path, name="bob"), graph=creature.graph_id, llm=ScriptedLLM([])
        )
        path = engine._session_stores[creature.graph_id].path
        service = LocalTerrariumService(engine)
        await _say(creature, "before")

        def answered(words):
            return lambda: any(
                message.content == words
                for message in creature.agent.controller.conversation.get_messages()
            )

        with _full(path):
            await _say(creature, "meanwhile")
            await service.regenerate(creature.creature_id)
            await wait_until(answered("three"), what="another answer")
            await service.edit_message(creature.creature_id, 3, "said better")
            await wait_until(answered("four"), what="the answer to the edit")
            await engine.remove_creature(second)
            assert _on_disk(path) == ["before", "one"]

        whole = ["before", "one", "meanwhile", "two", "meanwhile", "three"]
        whole += ["said better", "four"]
        await wait_until(lambda: _on_disk(path) == whole, what="the rows on disk")
        with closing(SessionStore.open_readonly(path)) as store:
            team = store.meta["live_graph_manifest"]["creatures"]
        assert [one["creature_id"] for one in team] == [creature.creature_id]


async def _is_refused(change, path):
    """It is told soon which file another program has."""
    with pytest.raises(ComputerRefusedError) as refused:
        await finish_within(change, "the answer that the file is held", 5)
    assert refused.value.code == HELD and path in str(refused.value)


@asynccontextmanager
async def _two_people(tmp_path):
    """An engine with alice and bob, who each talked in a session of their own."""
    async with Terrarium(session_dir=tmp_path / "sessions") as engine:
        people = {
            name: await engine.add_creature(
                _alice(tmp_path, name=name), llm=ScriptedLLM(["yes"] * 3)
            )
            for name in ("alice", "bob")
        }
        for person in people.values():
            await _say(person, "before")
        yield engine, people


def _path_of(engine, person):
    return engine._session_stores[person.graph_id].path


def _graphs(people):
    return {name: person.graph_id for name, person in people.items()}


async def _all_is_kept(engine, people, talked):
    """Everybody goes on, and the files have what was said, also by ``talked``."""
    for person in people.values():
        await _say(person, "after")
    paths = {name: _path_of(engine, person) for name, person in people.items()}
    await engine.shutdown()
    for name, path in paths.items():
        with closing(SessionStore.open_readonly(path)) as store:
            said = _said(store.get_events(name))
        middle = ["meanwhile", "yes"] if name == talked else []
        assert said == ["before", "yes", *middle, "after", "yes"]


@pytest.mark.parametrize(("locked", "talks"), [("alice", True), ("bob", False)])
async def test_a_team_joins_once_the_file_is_free(tmp_path, locked, talks):
    async with _two_people(tmp_path) as (engine, people):
        alice, bob = people.values()
        apart = _graphs(people)
        with _locked(_path_of(engine, people[locked])):
            if talks:
                await _say(people[locked], "meanwhile")
            join = engine.connect(alice, bob, channel="talk")
            await _is_refused(join, _path_of(engine, people[locked]))
            assert _graphs(people) == apart
        await engine.connect(alice, bob, channel="talk")
        assert alice.graph_id == bob.graph_id
        await engine.disconnect(alice, bob, channel="talk")
        await _all_is_kept(engine, people, locked if talks else None)


@pytest.mark.parametrize("talks", [True, False])
async def test_a_team_parts_once_the_file_is_free(tmp_path, talks):
    async with _two_people(tmp_path) as (engine, people):
        alice, bob = people.values()
        await engine.connect(alice, bob, channel="talk")
        together = _graphs(people)
        with _locked(_path_of(engine, alice)):
            if talks:
                await _say(alice, "meanwhile")
            part = engine.disconnect(alice, bob, channel="talk")
            await _is_refused(part, _path_of(engine, alice))
            assert _graphs(people) == together
        await engine.disconnect(alice, bob, channel="talk")
        assert alice.graph_id != bob.graph_id
        await _all_is_kept(engine, people, "alice" if talks else None)


async def test_ktui_shows_a_message_that_waits_for_the_file(tmp_path, monkeypatch):
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    app = App(backend="test", size=(100, 30), interrupt="event")

    def screen():
        return "\n".join(app.screen())

    async with Terrarium(session_dir=tmp_path / "sessions") as engine:
        creature = await engine.add_creature(
            _alice(tmp_path), llm=ScriptedLLM(["Thursday"])
        )
        settings = KtuiConfig(renderer="fullscreen")
        shell = KtuiShell(engine, creature.creature_id, settings, app=app)
        shell.attach(creature)
        running = asyncio.create_task(shell.run())
        await wait_until(lambda: shell.composer is not None, what="the composer")
        with _locked(engine._session_stores[creature.graph_id].path) as why:
            app.inject({"text": "what is due"}, {"key": "enter"})
            await wait_until(
                lambda: "queued · what is due" in screen(), what="the message"
            )
            assert "Thursday" not in screen()
            await wait_until(lambda: "Thursday" in screen(), what="the answer")
            assert why in screen() and "queued" not in screen()
        app.inject({"text": "/exit"}, {"key": "enter"})
        await finish_within(running, "ktui", 30)


class _FullFile(io.RawIOBase):
    """A file that takes nothing until there is room."""

    def __init__(self):
        self.room, self.text = False, b""

    def writable(self):
        return True

    def write(self, data):
        if not self.room:
            raise OSError(errno.ENOSPC, "No space left on device")
        self.text += bytes(data)
        return len(data)


async def test_a_full_disk_under_the_printed_output_does_not_end_the_turn(
    tmp_path, monkeypatch
):
    config = _alice(tmp_path, output="stdout")
    file = _FullFile()
    async with Terrarium(session_dir=tmp_path / "sessions") as engine:
        creature = await engine.add_creature(config, llm=ScriptedLLM(["one", "two"]))
        path = engine._session_stores[creature.graph_id].path
        printed = io.TextIOWrapper(io.BufferedWriter(file), encoding="utf-8")
        monkeypatch.setattr(sys, "stdout", printed)
        await _say(creature, "while it is full")
        assert _on_disk(path) == ["while it is full", "one"]
        file.room = True
        await _say(creature, "with room")
        monkeypatch.undo()
    assert b"one" in file.text and b"two" in file.text
