"""Going on in a session whose file is damaged, half converted or used by an older KT.

Every case damages the bytes of a real file and then uses the session the way a user
does: open it, write, close it, open it again.
"""

import asyncio
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import closing, contextmanager
from functools import partial
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium import Terrarium
from kohakuterrarium.errors import SessionDamagedError
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.routes.persistence.resume.opening import when_open
from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.session.migrations import ensure_latest_version
import kohakuterrarium.session.migrations.v4.migrate as migrate_module
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.repair import mend
from kohakuterrarium.session.repair.salvage import salvage
from kohakuterrarium.session.resume.open import open_store_with_migration
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.sync import NAMESPACE, SessionMirrorWriter
from kohakuterrarium.session.vault.apart import process
from kohakuterrarium.session.typed_inputs import left_waiting, take
from kohakuterrarium.studio.node.attach.event_stream import StreamOutput
from kohakuterrarium.studio.persistence.files.bring_in import import_session_file
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.persistence.session_index.reconcile import reconcile
from kohakuterrarium.studio.persistence.session_index.refresh import reconcile_guarded
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.studio.persistence.store import delete_session_files
from kohakuterrarium.terrarium.creature.kept_inputs import send_unsent
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.utils.file import atomic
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


def _destroy_page(path, name):
    """Overwrite the first page of a table or an index of a file nobody has open."""
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        size = db.execute("PRAGMA page_size").fetchone()[0]
        query = "SELECT rootpage FROM sqlite_master WHERE name=?"
        page = db.execute(query, (name,)).fetchone()[0]
    with open(path, "r+b") as file:
        file.seek((page - 1) * size)
        file.write(b"\xff" * size)


@pytest.mark.parametrize(
    ("version", "alone", "name"),
    [
        (3, True, "event_paths"),
        (3, True, "sqlite_autoindex_event_paths_1"),
        (3, True, "events"),
        (4, False, "events"),
        (4, False, "messages"),
        (4, False, "state"),
        (4, False, "meta"),
        (4, True, "events"),
        (4, True, "sqlite_autoindex_events_1"),
        (4, True, "messages"),
    ],
)
async def test_a_page_damaged_inside_a_file_is_found_before_anyone_writes(
    tmp_path, version, alone, name
):
    path = await _new_session(tmp_path, 3)
    used = path
    if version == 4:
        used = ensure_latest_version(path)
        await _write(path, "said in the new file")
        if alone:
            path.unlink()
    _destroy_page(used, name)

    had, notes = await _write(path, "the third question")
    assert had == FIRST + (["said in the new file"] if version == 4 else [])
    assert [note["kind"] for note in notes] == ["damaged"]
    # What was said after the repair is really in the file.
    had, notes = await _write(path, "the fourth question")
    assert had[-1] == "the third question" and len(notes) == 1


_HOLD = """
import sqlite3, sys
db = sqlite3.connect(sys.argv[1], isolation_level=None)
db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
db.execute("PRAGMA journal_mode=DELETE")
db.execute("BEGIN EXCLUSIVE")
print("held", flush=True)
sys.stdin.read()
"""


@contextmanager
def _held_by_another_program(path):
    command, pipe = [sys.executable, "-c", _HOLD, str(path)], subprocess.PIPE
    with subprocess.Popen(command, stdin=pipe, stdout=pipe) as other:
        assert other.stdout.readline().strip() == b"held"
        yield
        other.stdin.close()


async def test_a_file_that_is_locked_is_not_damaged(tmp_path, monkeypatch):
    path = await _new_session(tmp_path, 3)
    new = ensure_latest_version(path)
    await _write(path, "only in the new file")
    monkeypatch.setattr(process, "BUSY_SECONDS", 0)
    with _held_by_another_program(new):
        assert not mend.mend_if_broken(new, thorough=True)
        with pytest.raises(sqlite3.OperationalError):
            salvage(new, tmp_path / "left")

    had, notes = await _write(path, "the last question")
    assert had == [*FIRST, "only in the new file"] and not notes
    assert not list(tmp_path.glob("*.damaged-*"))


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


_KILLED = """
import os, sys
from kohakuterrarium.session.repair import mend
mend.replace_file = lambda *files: os._exit(3)
mend.mend_if_broken(mend.Path(sys.argv[1]), thorough=True)
"""


async def test_a_repair_that_is_killed_is_done_again_without_a_trace(tmp_path):
    path = await _new_session(tmp_path, 3)
    new = ensure_latest_version(path)
    await _write(path, "said in the new file")
    _destroy_page(new, "events")
    command = [sys.executable, "-c", _KILLED, str(new)]
    killed = await asyncio.to_thread(subprocess.run, command, timeout=60)
    assert killed.returncode == 3 and list(tmp_path.glob(".*.migrating"))

    had, notes = await _write(path, "the last question")
    assert had == [*FIRST, "said in the new file"] and len(notes) == 1
    assert not list(tmp_path.glob(".*.migrating*"))
    asides = [f for f in tmp_path.glob("*.damaged-*") if f.name[-1].isdigit()]
    assert len(asides) == 1


async def test_a_file_that_is_no_session_is_left_as_it_is(tmp_path):
    path = tmp_path / "s.kohakutr"
    path.write_bytes(b"garbage" * 5000)
    async with Terrarium() as engine:
        with pytest.raises(Exception):
            await engine.adopt_session(str(path))
    assert path.read_bytes() == b"garbage" * 5000
    assert not list(tmp_path.glob("*.damaged-*"))


async def test_a_session_used_since_its_conversion_opens_at_the_first_try(tmp_path):
    """The old file beside the broken one names another state of the same session."""
    path = await _new_session(tmp_path, 3)
    new = ensure_latest_version(path)
    await _write(path, "said in the new file")
    with closing(sqlite3.connect(new)) as db:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    new.write_bytes(new.read_bytes()[: new.stat().st_size * 95 // 100])

    had, notes = await _write(path, "the third question")
    assert had[: len(FIRST)] == FIRST
    assert [note["kind"] for note in notes] == ["damaged"]


async def test_a_repair_keeps_what_an_older_kt_added_apart(tmp_path):
    path = await _new_session(tmp_path, 3)
    new = ensure_latest_version(path)
    await _write(path, "said in the new file")
    _an_older_kt_writes(path, "written with 2.1", 3)
    _an_older_kt_writes(path, "and once more", 4)
    _destroy_page(new, "messages")

    had, notes = await _write(path, "the third question")
    assert had == [*FIRST, "said in the new file"]
    assert {note["kind"] for note in notes} == {"damaged", "went_on"}
    with _store(new, read_only=True) as store:
        ids = [event["event_id"] for event in store.get_events("alice")]
    assert ids == sorted(set(ids))
    [older] = tmp_path.glob("s-older*.kohakutr")
    had, _ = await _write(older, "going on there")
    assert had[: len(FIRST)] == FIRST and had[-1] == "and once more"


async def test_who_opens_a_file_that_is_being_mended_waits(tmp_path, monkeypatch):
    path = await _new_session(tmp_path, 3)
    new = ensure_latest_version(path)
    new.write_bytes(_cut(new.read_bytes()))
    refused = threading.Event()
    alone, read = mend.replacing, mend.salvage

    @contextmanager
    def seen(*args):
        with alone(*args) as mine:
            if not mine:
                refused.set()
            yield mine

    def slowly(source, target):
        count = read(source, target)
        assert refused.wait(30)
        return count

    monkeypatch.setattr(mend, "replacing", seen)
    monkeypatch.setattr(mend, "salvage", slowly)

    def words():
        store = open_store_with_migration(path)
        try:
            events = store.get_events("alice")
            return [e["content"] for e in events if e["type"] == "user_message"]
        finally:
            store.close(update_status=False)

    both = [asyncio.to_thread(words) for _ in range(2)]
    assert await asyncio.gather(*both) == [FIRST, FIRST]
    asides = [f for f in tmp_path.glob("*.damaged-*") if f.name[-1].isdigit()]
    assert len(asides) == 1


async def test_a_repair_waits_for_who_is_just_reading_the_file(tmp_path, monkeypatch):
    path = await _new_session(tmp_path, 4)
    _destroy_page(path, "sqlite_autoindex_events_1")
    read = mend.salvage
    with closing(sqlite3.connect(path, check_same_thread=False)) as reader:

        def meanwhile(source, target):
            reader.execute("PRAGMA journal_mode=WAL")
            reader.execute("SELECT COUNT(*) FROM meta").fetchone()
            assert mend.wal_path(path).exists()
            return read(source, target)

        def reads_no_more(seconds):
            reader.close()
            time.sleep(seconds)

        clock = SimpleNamespace(monotonic=time.monotonic, sleep=reads_no_more)
        with monkeypatch.context() as patch:
            patch.setattr(mend, "salvage", meanwhile)
            patch.setattr(atomic, "time", clock)
            await asyncio.to_thread(ensure_latest_version, path, thorough=True)
    had, notes = await _write(path, "the third question")
    assert had == FIRST and [note["kind"] for note in notes] == ["damaged"]


class _Machine:
    """The line from the machine ``w1`` to the host's copies of its sessions."""

    def register_app_extension(self, _namespace, handler):
        self._handler = handler

    def unregister_app_extension(self, _namespace):
        return True

    async def send(self, kind, **body):
        ids = {"request_id": None, "in_reply_to": None}
        message = AppMessage(NAMESPACE, kind, {"session_id": "s", **body}, "w1", **ids)
        return await self._handler(message)

    async def tell(self, number, words):
        data = {"type": "note", "content": words}
        await self.send("event", key=f"alice:e{number:06d}", data=data)


async def test_what_a_machine_sends_while_its_copy_is_mended_is_kept(
    tmp_path, monkeypatch
):
    line = _Machine()
    mirror = SessionMirrorWriter(line, tmp_path)
    await line.send("meta", meta={"agents": ["alice"]})
    await line.tell(0, "one")
    path = mirror.path_of("s")
    mirror.close()
    _destroy_page(path, "sqlite_autoindex_events_1")
    begun, go_on, read = threading.Event(), threading.Event(), mend.salvage

    def slowly(source, target):
        begun.set()
        assert go_on.wait(30)
        return read(source, target)

    monkeypatch.setattr(mend, "salvage", slowly)
    mirror = SessionMirrorWriter(line, tmp_path)
    try:
        mending = asyncio.create_task(
            asyncio.to_thread(ensure_latest_version, path, thorough=True)
        )
        assert await asyncio.to_thread(begun.wait, 30)
        await line.tell(1, "two")
        asked = asyncio.create_task(line.send("ends"))
        await asyncio.sleep(0)
        go_on.set()
        await mending
        assert (await asked)["ends"]["alice"][0] == 3
        events = mirror.store_for("s").get_events("alice")
    finally:
        mirror.close()
    assert sorted(e.get("content", e["type"]) for e in events) == [
        "file_note",
        "one",
        "two",
    ]
    asides = [f for f in tmp_path.glob("*.damaged-*") if f.name[-1].isdigit()]
    assert len(asides) == 1


async def test_a_save_that_fails_is_told_at_once_and_tried_again(tmp_path):
    path = await _new_session(tmp_path, 4)
    async with Terrarium() as engine:
        await engine.adopt_session(str(path))
        [creature] = engine.list_creatures()
        with closing(sqlite3.connect(path, isolation_level=None)) as db:
            db.execute(
                "CREATE TRIGGER full BEFORE INSERT ON events "
                "BEGIN SELECT RAISE(ABORT, 'the disk is full'); END"
            )
            frames = asyncio.Queue()
            page = StreamOutput("alice", frames, agent=creature.agent)
            creature.agent.output_router.add_secondary(page)
            for words in ("not saved", "nor this"):
                assert (await creature.agent.run(words)).ok
            db.execute("DROP TRIGGER full")
        sent = [frames.get_nowait() for _ in range(frames.qsize())]
        notes = [f["note"] for f in sent if f.get("activity_type") == "file_note"]
        assert [note["kind"] for note in notes] == ["not_saved"]
        assert "the disk is full" in notes[0]["error"]

    had, notes = await _write(path, "the last question")
    assert had == [*FIRST, "not saved", "nor this"]
    assert [note["kind"] for note in notes] == ["not_saved"]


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


@pytest.mark.parametrize("stem", ["s", "[a] s"])
async def test_words_an_older_kt_adds_become_a_session_of_their_own(tmp_path, stem):
    path = await _new_session(tmp_path, 3)
    path = path.rename(tmp_path / f"{stem}.kohakutr")
    team = [{"sid": "s", "on_node": "w1"}, {"sid": "other", "on_node": "w2"}]
    with _store(path) as store:
        store.meta["cluster_members"] = team
    new = ensure_latest_version(path)
    index = SessionIndex(tmp_path / ".index.kvault")
    try:
        assert list(_listed(index, tmp_path)) == [new.name]

        _an_older_kt_writes(path, "written with 2.1", 3)
        rows = _listed(index, tmp_path)
        [older] = rows.keys() - {new.name}
        assert rows[older]["last_user"] == "written with 2.1"
        assert rows[older]["title"] and rows[older]["parent_session_id"] == "s"
        apart = read_session_meta(tmp_path / older)
        assert apart["session_id"] != "s" and "cluster_members" not in apart
        assert read_session_meta(new)["cluster_members"] == team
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


@pytest.mark.parametrize("broken", ["", "cut off", "inside"])
async def test_a_file_of_a_newer_format_can_be_brought_in(tmp_path, broken):
    (tmp_path / "from").mkdir()
    path = await _new_session(tmp_path / "from", 4)
    if broken == "inside":
        _destroy_page(path, "sqlite_autoindex_events_1")
    if broken == "cut off":
        # The end of the file is missing, as after a download that was cut off.
        path.write_bytes(path.read_bytes()[:-8192])
        path.with_name("s.kohakutr").unlink()

    name = import_session_file(path, tmp_path / "to")

    had, notes = await _write(tmp_path / "to" / f"{name}.kohakutr", "a new question")
    assert [note["kind"] for note in notes] == (["damaged"] if broken else [])
    assert broken == "cut off" or had == FIRST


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


_TAKE_ALONE = """
import sqlite3, sys
db = sqlite3.connect(sys.argv[1], timeout=0, isolation_level=None)
print(db.execute("PRAGMA locking_mode=EXCLUSIVE").fetchone()[0], flush=True)
try:
    db.execute("PRAGMA journal_mode=DELETE").fetchone()
    db.execute("BEGIN EXCLUSIVE")
    print("alone")
except sqlite3.OperationalError:
    print("in use")
"""


def _locks_of_this_process(path):
    """The locks SQLite has on a file here, which Linux drops with any closed handle."""
    file, me = f":{path.stat().st_ino}", str(os.getpid())
    with open("/proc/locks", encoding="utf-8") as table:
        rows = [line.split()[1:] for line in table]
    return sorted(
        r for r in rows if r[0] == "POSIX" and me in r and r[4].endswith(file)
    )


async def _download_while_it_runs(path, taken):
    """All that was said is in the download, and nobody else gets the file afterwards."""
    with _store(path) as store:
        event = {"content": "said a moment ago"}
        store.append_event("alice", "user_input", event)
        locks = _locks_of_this_process(path) if sys.platform == "linux" else None
        with TestClient(create_app()) as client:
            answer = client.get("/api/sessions/s/file")
        assert answer.status_code == 200
        if locks is not None:
            assert locks and _locks_of_this_process(path) == locks
        command = [sys.executable, "-c", _TAKE_ALONE, str(path)]
        other = subprocess.run(command, capture_output=True, text=True, timeout=30)
        assert other.stdout.split("\n")[1] == "in use", other
    taken.mkdir()
    copy = taken / path.name
    copy.write_bytes(answer.content)
    with _store(copy) as store:
        said = [e.get("content") for e in store.get_events("alice")]
    assert said[-1] == "said a moment ago"
    assert not list(path.parent.glob(".*.migrating*"))


async def test_a_damaged_session_stays_listed_until_its_user_decides(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    old = await _new_session(tmp_path, 3)
    path = ensure_latest_version(old)
    old.unlink()
    index = SessionIndex(tmp_path / ".index.kvault")
    try:
        await _download_while_it_runs(path, tmp_path / "taken")
        whole = _listed(index, tmp_path)[path.name]
        assert whole["damage"] == ""

        # A part is lost: the rest is still shown, which leaves the file free to be mended.
        _destroy_page(path, "state")
        assert _listed(index, tmp_path)[path.name]["damage"] == ""
        with TestClient(create_app()) as client:
            assert client.get("/api/sessions/s/tree").status_code == 200
        had, _ = await _write(path, "the third question")
        assert had == FIRST
        assert _listed(index, tmp_path)[path.name]["last_user"] == "the third question"

        # A view cannot do without this part: from then on the list tells of it too, still
        # knows what the session was, and resuming mends it.
        _destroy_page(path, "sqlite_autoindex_channels_1")
        assert _listed(index, tmp_path)[path.name]["damage"] == ""
        with TestClient(create_app()) as client:
            assert client.get("/api/sessions/s/tree").status_code == 409
        row = _listed(index, tmp_path)[path.name]
        assert row["damage"] == "repairable"
        assert row["last_user"] == "the third question"
        assert reconcile(index, tmp_path).read == 0
        had, _ = await _write(path, "the fourth question")
        assert had == [*FIRST, "the third question"]
        row = _listed(index, tmp_path)[path.name]
        assert row["damage"] == "" and row["last_user"] == "the fourth question"

        # Nothing is left: it cannot be resumed, and only its user deletes it.
        rubbish = b"\x07" * path.stat().st_size
        path.write_bytes(rubbish)
        os.utime(path, (time.time() - 60,) * 2)
        row = _listed(index, tmp_path)[path.name]
        assert row["damage"] == "unreadable"
        assert row["last_user"] == "the fourth question"
        with pytest.raises(SessionDamagedError, match=path.name):
            await _write(path, "nobody hears this")
        assert path.read_bytes() == rubbish
        delete_session_files("s", tmp_path)
        assert not _listed(index, tmp_path)
    finally:
        index.close()
