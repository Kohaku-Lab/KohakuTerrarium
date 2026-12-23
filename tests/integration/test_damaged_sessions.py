"""Going on in a session whose file is damaged, half converted or used by an older KT.

Every case damages the bytes of a real file and then uses the session the way a user
does: open it, write, close it, open it again.
"""

import asyncio
import os
import shutil
import sqlite3
import time
from contextlib import closing, contextmanager
from functools import partial

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.api.routes.persistence.resume.opening import when_open
from kohakuterrarium.session.migrations import ensure_latest_version
import kohakuterrarium.session.migrations.v4.migrate as migrate_module
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.repair import mend
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.typed_inputs import left_waiting, take
from kohakuterrarium.studio.persistence.import_file import import_session_file
from kohakuterrarium.studio.persistence.resume import resume_session
from kohakuterrarium.studio.persistence.session_index.refresh import reconcile_guarded
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.studio.persistence.store import delete_session_files
from kohakuterrarium.terrarium.creature.kept_inputs import send_unsent
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.waiting import wait_until

FIRST = ["the first question", "the second question"]


def _config(folder):
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: alice\ncontroller:\n  tool_format: bracket\n"
        "system_prompt: Answer.\ninput:\n  type: none\noutput:\n  type: none\n"
    )
    return str(folder)


@contextmanager
def _store(path, **options):
    store = SessionStore(path, **options)
    try:
        yield store
    finally:
        store.close(update_status=False)


async def _new_session(folder, version):
    """A session with two answered questions in a file of the given format."""
    path = folder / "s.kohakutr"
    store = SessionStore(path)
    store.init_meta("s", "agent", _config(folder / "alice"), str(folder), ["alice"])
    store.meta["format_version"] = 3
    store.flush()
    async with Terrarium() as engine:
        creature = await engine.add_creature(
            str(folder / "alice"), llm=ScriptedLLM(["one", "two"]), session=store
        )
        for question in FIRST:
            async for _ in creature.chat(question):
                pass
    return path if version == 3 else ensure_latest_version(path)


async def _write(path, words):
    """Open the session, write ``words``, close it; what the model had and the notes."""
    async with Terrarium() as engine:
        await engine.adopt_session(str(path))
        [creature] = engine.list_creatures()
        had = _words(creature.agent.controller.conversation.get_messages())
        async for _ in creature.chat(words):
            pass
        store = engine._session_stores[creature.graph_id]
        notes = [e for e in store.get_events("alice") if e["type"] == "file_note"]
        return had, notes


def _words(messages):
    return [m.content for m in messages if m.role == "user"]


def _damage(path, table, key):
    """Cut the stored value of the last row of ``table`` whose name fits ``key``."""
    with closing(sqlite3.connect(path)) as db, db:
        query = f"SELECT key, value FROM {table} WHERE CAST(key AS TEXT) GLOB ?"
        name, value = db.execute(f"{query} ORDER BY key DESC", (key,)).fetchone()
        cut = value[: max(4, len(value) // 2)]
        db.execute(f"UPDATE {table} SET value=? WHERE key=?", (cut, name))


@pytest.mark.parametrize(
    ("version", "table", "key"),
    [
        (3, "conversation", "alice"),
        (3, "state", "alice:branch_snapshots"),
        (3, "event_paths", "*"),
        (3, "meta", "agents"),
        (4, "messages", "r:alice:*"),
        (4, "messages", "c:*"),
        (4, "event_paths", "*"),
        (4, "meta", "agents"),
        (4, "meta", "format_version"),
    ],
)
async def test_one_damaged_row_costs_nothing_that_is_elsewhere(
    tmp_path, version, table, key
):
    path = await _new_session(tmp_path, version)
    if table == "messages" and key == "c:*":
        # Only a conversation of 32 messages has a segment of its own.
        with _store(path) as store:
            long = [{"role": "user", "content": f"{i}"} for i in range(70)]
            store.save_conversation("bob", long)
    _damage(path, table, key)

    had, _ = await _write(path, "the third question")
    assert had == FIRST
    had, notes = await _write(path, "the fourth question")
    assert had == [*FIRST, "the third question"]
    # A row made again from the others leaves no line, and none twice.
    assert len(notes) <= 1


@pytest.mark.parametrize("version", [3, 4])
async def test_a_damaged_event_is_left_out_and_counted(tmp_path, version):
    path = await _new_session(tmp_path, version)
    with closing(sqlite3.connect(path)) as db, db:
        query = "SELECT key FROM events WHERE instr(value, CAST(? AS BLOB))"
        rows = db.execute(query, (FIRST[0],)).fetchall()
        db.executemany("UPDATE events SET value=x'894B0101' WHERE key=?", rows)
        db.execute("DELETE FROM conversation")
        db.execute("DELETE FROM messages")
        saved = (b"alice:branch_snapshots",)
        db.execute("DELETE FROM state WHERE key=?", saved)

    had, notes = await _write(path, "the third question")
    assert had == [FIRST[1]]
    assert [(n["kind"], n["entries"]) for n in notes] == [("unreadable", len(rows))]
    had, notes = await _write(path, "the fourth question")
    assert had == [FIRST[1], "the third question"]
    assert len(notes) == 1


@pytest.mark.parametrize("version", [3, 4])
async def test_a_damaged_row_of_the_state_is_counted_once(tmp_path, version):
    path = await _new_session(tmp_path, version)
    with _store(path) as store:
        store.state["alice:scratchpad"] = {"plan": "read the notes " * 9}
    _damage(path, "state", "alice:scratchpad")

    had, notes = await _write(path, "the third question")

    assert had == FIRST
    assert [(n["kind"], n["others"]) for n in notes] == [("unreadable", 1)]


def _cut(data):
    return data[: len(data) // 2]


@pytest.mark.parametrize(
    "break_it",
    [lambda data: b"", _cut, lambda data: b"garbage" * 5000],
    ids=["empty", "cut off", "garbage"],
)
async def test_a_broken_new_file_is_put_aside_and_made_again(tmp_path, break_it):
    path = await _new_session(tmp_path, 3)
    new = ensure_latest_version(path)
    broken = break_it(new.read_bytes())
    new.write_bytes(broken)
    old = path.read_bytes()

    had, notes = await _write(path, "the third question")

    assert had == FIRST
    [note] = notes
    assert note["kind"] == "damaged" and note["from_old"]
    with open(note["file"], "rb") as aside:
        assert aside.read() == broken
    assert path.read_bytes() == old
    had, _ = await _write(path, "the fourth question")
    assert had == [*FIRST, "the third question"]

    delete_session_files("s", tmp_path)
    assert not [f for f in tmp_path.glob("s.kohakutr*") if "lock" not in f.name]


async def test_a_file_cut_off_gives_what_is_left_of_it(tmp_path):
    path = await _new_session(tmp_path, 3)
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        page = db.execute("PRAGMA page_size").fetchone()[0]
        pages = db.execute("PRAGMA page_count").fetchone()[0]
    path.write_bytes(path.read_bytes()[: page * (pages - 2)])

    _, notes = await _write(path, "the third question")
    assert [note["kind"] for note in notes] == ["damaged"]
    assert os.path.exists(notes[0]["file"])
    had, _ = await _write(path, "the fourth question")
    assert had[-1] == "the third question"


async def test_a_stop_while_mending_leaves_a_file_to_open(tmp_path, monkeypatch):
    path = await _new_session(tmp_path, 3)
    new = ensure_latest_version(path)
    broken = _cut(new.read_bytes())
    new.write_bytes(broken)

    def stopped(source, target):
        assert new.read_bytes() == broken
        raise KeyboardInterrupt

    with monkeypatch.context() as patched:
        patched.setattr(mend.os, "replace", stopped)
        with pytest.raises(KeyboardInterrupt):
            ensure_latest_version(path)
    assert new.read_bytes() == broken
    had, _ = await _write(path, "the third question")
    assert had == FIRST


async def test_a_file_that_is_no_session_is_left_as_it_is(tmp_path):
    path = tmp_path / "s.kohakutr"
    path.write_bytes(b"garbage" * 5000)
    async with Terrarium() as engine:
        with pytest.raises(Exception):
            await engine.adopt_session(str(path))
    assert path.read_bytes() == b"garbage" * 5000
    assert not list(tmp_path.glob("*.damaged-*"))


async def test_what_is_written_during_the_conversion_arrives(tmp_path, monkeypatch):
    path = await _new_session(tmp_path, 3)
    convert, times = migrate_module.convert_events, []

    def slow(store, **options):
        if not times:
            with _store(path) as other:
                other.meta["name"] = "renamed meanwhile"
                other.append_event("alice", "text_chunk", {"content": "late"})
        times.append(1)
        return convert(store, **options)

    monkeypatch.setattr(migrate_module, "convert_events", slow)
    new = ensure_latest_version(path)
    assert read_session_meta(new)["name"] == "renamed meanwhile"
    with _store(new, read_only=True) as store:
        assert any(e.get("content") == "late" for e in store.get_events("alice"))


def _listed(index, folder):
    reconcile_guarded(folder, index, full_rescan=False)
    return {row["filename"]: row for row in index.iter_entries()}


def _an_older_kt_writes(path, words, turn):
    with _store(path) as store:
        for kind in ("user_message", "text_chunk"):
            data = {"content": words}
            store.append_event("alice", kind, data, turn_index=turn, branch_id=1)
        said = store.load_conversation("alice")
        roles = ("user", "assistant")
        said += [{"role": role, "content": words} for role in roles]
        store.save_conversation("alice", said)
    past = time.time() - 600
    os.utime(path, (past, past + turn))


async def test_words_an_older_kt_adds_become_a_session_of_their_own(tmp_path):
    path = await _new_session(tmp_path, 3)
    new = ensure_latest_version(path)
    index = SessionIndex(tmp_path / ".index.kvault")
    try:
        assert list(_listed(index, tmp_path)) == [new.name]

        _an_older_kt_writes(path, "written with 2.1", 3)
        rows = _listed(index, tmp_path)
        [older] = rows.keys() - {new.name}
        assert rows[older]["last_user"] == "written with 2.1"
        assert rows[older]["title"] and rows[older]["parent_session_id"] == "s"
        assert read_session_meta(tmp_path / older)["session_id"] != "s"
        assert _listed(index, tmp_path).keys() == rows.keys()

        # Written on again before anyone opened it: the same session has it all.
        _an_older_kt_writes(path, "and once more", 4)
        assert _listed(index, tmp_path)[older]["last_user"] == "and once more"

        # Once it is used it is never made anew.
        await _write(tmp_path / older, "answered here")
        _an_older_kt_writes(path, "after that", 5)
        rows = _listed(index, tmp_path)
        assert len(rows) == 3
        assert {row["last_user"] for row in rows.values()} == {
            FIRST[1],
            "answered here",
            "after that",
        }
    finally:
        index.close()

    had, notes = await _write(new, "the third question")
    assert had == FIRST
    assert [(note["kind"], note["file"]) for note in notes] == [
        ("went_on", str(path))
    ] * 2


@pytest.mark.parametrize("between", [False, True], ids=["one", "two"])
async def test_opening_tells_of_an_older_kt_without_the_list(tmp_path, between):
    """Also when it wrote in the older of two files."""
    path = await _new_session(tmp_path, 3)
    if between:
        shutil.copy(path, f"{path}.v3")
        with _store(path) as store:
            store.meta["format_version"] = 2
    ensure_latest_version(path)
    _an_older_kt_writes(path, "written with 2.1", 3)

    had, notes = await _write(path, "the third question")
    assert had == FIRST and len(notes) == 1
    [older] = tmp_path.glob("s-older*.kohakutr")
    had, _ = await _write(older, "going on there")
    assert had[-1] == "written with 2.1"


@pytest.mark.parametrize("broken", [False, True])
async def test_a_file_of_a_newer_format_can_be_brought_in(tmp_path, broken):
    (tmp_path / "from").mkdir()
    path = await _new_session(tmp_path / "from", 4)
    if broken:
        # The end of the file is missing, as after a download that was cut off.
        path.write_bytes(path.read_bytes()[:-8192])
        path.with_name("s.kohakutr").unlink()

    name = import_session_file(path, tmp_path / "to")

    had, notes = await _write(tmp_path / "to" / f"{name}.kohakutr", "a new question")
    assert [note["kind"] for note in notes] == (["damaged"] if broken else [])
    assert broken or had == FIRST


async def test_a_message_that_waited_in_the_old_file_gets_its_turn_once(tmp_path):
    """Two clients open the session, the second while the first converts it."""
    path = await _new_session(tmp_path, 3)
    with _store(path) as store:
        take(store, "alice", {"id": "typed", "content": "never sent"})
    new = path.with_name("s.kohakutr-v4")

    async with Terrarium(session_dir=str(tmp_path)) as engine:
        service = LocalTerrariumService(engine)
        first = asyncio.create_task(resume_session(service, path))
        await wait_until(new.exists)
        second = await when_open(partial(resume_session, service, path))
        assert (await first).session_id == second.session_id

        [creature] = engine.list_creatures()
        store = engine._session_stores[creature.graph_id]
        await wait_until(lambda: send_unsent(engine, creature, ["typed"]))
        conversation = creature.agent.controller.conversation
        await wait_until(
            lambda: _words(conversation.get_messages())[-1] == "never sent"
        )
        await wait_until(lambda: not left_waiting(store, "alice"))

    had, _ = await _write(path, "the last question")
    assert had == [*FIRST, "never sent"]
