"""v2 and v3 to v4 migration against real session files."""

import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import pytest
from kohakuvault import KohakuVaultError

from tests.helpers.sessions.older_conversations import (
    save_checkpoint,
    save_whole,
)
from tests.helpers.sessions.saved_lines import conversation_on
from kohakuterrarium.session.building import ABANDONED_SECONDS
from kohakuterrarium.session.migrations import MIGRATORS, ensure_latest_version
import kohakuterrarium.session.migrations.v4.migrate as migrate_module
from kohakuterrarium.session.migrations.v4 import copying
from kohakuterrarium.session.migrations.v4.migrate import migrate_v2, migrate_v3
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.occupancy.gate import resource_gate
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.conversation.lines import Lines
from kohakuterrarium.session.typed_inputs import TYPED_PREFIX
from kohakuterrarium.session.vault.io import read_prefix
from kohakuterrarium.session.vault.pages import SESSION_PAGE_SIZE, page_size
from kohakuterrarium.studio.persistence.viewer.paths import is_session_file_name
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest, DriveQuery
from kohakuterrarium.terrarium.drive.store.store import open_session_drive_repository
from kohakuterrarium.utils.progress import progress_sink

AGENT = "alice"
HEAVY = 200_000
both = pytest.mark.parametrize("version", [2, 3])


def _session_files(folder):
    return sorted(
        p.name
        for p in folder.iterdir()
        if is_session_file_name(p.name) and not p.name.endswith(("-wal", "-shm"))
    )


def _build(path, version, turns=40):
    store = SessionStore(path)
    store.init_meta("sess", "agent", "/p", "/w", [AGENT])
    store.meta["format_version"] = version
    lineage = []
    for turn in range(1, turns + 1):
        for kind in ("user_message", "text_chunk", "token_usage"):
            store.append_event(
                AGENT,
                kind,
                {"content": f"turn {turn} searchable words"},
                turn_index=turn,
                branch_id=1,
                parent_branch_path=list(lineage),
            )
        lineage.append((turn, 1))
    store.append_event(
        AGENT,
        "user_message",
        {"content": "a second branch"},
        turn_index=3,
        branch_id=2,
        parent_branch_path=lineage[:2],
    )
    store.append_event(
        AGENT,
        "user_message",
        {"content": "an attachment " + "x" * HEAVY},
        turn_index=turns,
        branch_id=1,
        parent_branch_path=lineage[:-1],
    )
    on_first = {"turn_index": turns, "branch_id": 1}
    on_first["parent_branch_path"] = lineage[:-1]
    for kind, data in (
        ("note_changed", {"key": "k", "value": "v"}),
        ("entry_changed", {"note": "plan", "text": "t", "where": "team"}),
        ("text_chunk", {"content": "repeated searchable words", "carried": True}),
        ("inbound_message", {"content": "from a channel", "message_id": "m1"}),
        ("context_rewound", {"turn": turns, "kept": 1, "messages_removed": 1}),
    ):
        store.append_event(AGENT, kind, data, **on_first)
    store.meta["started_by"] = {"kind": "gem", "id": "g", "call": "c", "seen": False}
    _save_conversations(store, lineage)
    store.save_channel_message("ops", {"sender": AGENT, "content": "channel note"})
    store.save_job("job-1", {"status": "completed"})
    store.state["custom:key"] = {"kept": True}
    # Notes of the team, one named like a creature's saved conversations.
    for name in ("plan", "a:branch_snapshots", "a:snapshot_branch"):
        store.state[f"team_note:{name}"] = {"note": name, "text": "shared"}
    store.flush()
    snapshot = _contents(store)
    field = "parent_branch_path" if version == 2 else "pbn"
    assert all(field in row for row in store.events.raw.values())
    assert not list(store.messages.keys())
    store.close(update_status=False)
    return snapshot


def _save_conversations(store, lineage):
    """Two branches of one creature, a cleared one and one without checkpoints."""
    words = "word " * 60
    for number, path in enumerate((lineage, [*lineage[:2], (3, 2)]), start=1):
        turn, branch = path[-1]
        asked = {"turn_index": turn, "branch_id": branch, "origin_known": True}
        summary = {
            "role": "assistant",
            "content": f"so far, on branch {branch} {words}",
        }
        summary["metadata"] = {
            "compact_summary": True,
            "compact_source_path": [list(pair) for pair in path[:-1]],
        }
        save_checkpoint(
            store,
            AGENT,
            [
                summary,
                {"role": "user", "content": f"last, of {branch}", "metadata": asked},
            ],
            branch={
                "turn_index": turn,
                "branch_id": branch,
                "parent_branch_path": path[:-1],
            },
            watermark=store.max_event_id(AGENT),
            compact_state={"compact_count": number, "last_compact_time": 1.5},
            preserve_other_paths=True,
        )
    save_whole(store, "bob", [{"role": "user", "content": "one " + words}])
    store.state["carol:branch_snapshots"] = []
    store.state[f"{TYPED_PREFIX}{AGENT}"] = {
        "taken": ["e1"],
        "waiting": [{"id": "e2", "content": "later"}],
    }
    store.state["dave:branch_snapshots"] = [{"path": "damaged"}]


def _contents(store):
    return {
        "events": store.get_events(AGENT),
        "team notes": list(read_prefix(store.state, "team_note:")),
        "started_by": store.meta.get("started_by"),
        "keys": [key.decode() for key in store.events.keys()],
        "channel": store.get_channel_messages("ops"),
        "job": store.load_job("job-1"),
        "state": store.state.get("custom:key"),
        "typed": store.state.get(f"{TYPED_PREFIX}{AGENT}"),
        "max_id": store.global_max_event_id,
        "conversations": {
            name: store.load_conversation(name)
            for name in (AGENT, "bob", "carol", "dave", "nobody")
        },
    }


def test_migrated_file_reads_the_same_and_stores_nodes(tmp_path):
    source = tmp_path / "s.kohakutr.v2"
    target = tmp_path / "s.kohakutr-v4"
    before = _build(source, 2, turns=300)
    source_bytes = source.read_bytes()

    migrate_v2(str(source), str(target))

    assert source.read_bytes() == source_bytes
    # The freed space is returned, not left as empty pages.
    assert target.stat().st_size < source.stat().st_size * 0.8
    store = SessionStore(target)
    try:
        assert _contents(store) == before
        assert before["typed"]["waiting"], "a typed message must be there to keep"
        meta = store.load_meta()
        assert meta["format_version"] == 4
        assert meta["migrated_from"]["source_version"] == 2
        assert meta["migrated_from"]["migrated_from"] == str(source)
        assert meta["lineage"]["migration"]["migrator"] == "v2_to_v4"
        raw = list(store.events.raw.values())
        coded = [row for row in raw if "pbn" in row]
        whole = [row for row in raw if "parent_branch_path" in row]
        assert len(coded) + len(whole) == len(raw)
        # Rows whose path is a real share of them now name a node.
        assert len(coded) > len(raw) * 0.8
        # A row dwarfing its path, or with almost no path, was left alone.
        assert any(len(row["content"]) > HEAVY for row in whole)
        assert all(
            len(row["parent_branch_path"]) < 10 or len(row["content"]) > HEAVY
            for row in whole
        )
        # One node per distinct lineage step that a rewritten row names.
        assert 280 <= len(store.event_paths) <= 299
        # A migrated store keeps writing nodes.
        _, appended = store.append_event(
            AGENT, "text", {}, turn_index=2, branch_id=1, parent_branch_path=[(1, 1)]
        )
        store.flush()
        newest = [
            row for row in store.events.raw.values() if row["event_id"] == appended
        ]
        assert "pbn" in newest[0]
    finally:
        store.close(update_status=False)


@both
def test_a_damaged_row_does_not_come_over_and_is_counted(tmp_path, version):
    source, target = tmp_path / "s.kohakutr", tmp_path / "s.v4.kohakutr"
    _build(source, version, turns=3)
    with closing(SessionStore(source)) as store:
        store.meta["extra"] = store.state["alice:extra"] = {"kept": "x" * 90}
        store.save_channel_message("ops", {"content": "y" * 90})
        store.save_subagent(AGENT, "explore", 0, {"task": "z" * 90})
        store.save_job("job-2", {"status": "w" * 90})
    damaged = {
        "meta": "extra",
        "state": "alice:extra",
        "channels": "ops:m000001",
        "subagents": "alice:explore:0:meta",
        "jobs": "job-2",
    }
    with closing(sqlite3.connect(source)) as db, db:
        for table, key in damaged.items():
            change = f"UPDATE {table} SET value = x'894B0101' WHERE key = ?"
            assert db.execute(change, (key.encode(),)).rowcount == 1
    {2: migrate_v2, 3: migrate_v3}[version](str(source), str(target))
    with closing(sqlite3.connect(target)) as db:
        for table, key in damaged.items():
            query = f"SELECT count(*) FROM {table} WHERE key = ?"
            assert db.execute(query, (key.encode(),)).fetchone() == (0,), table
    with closing(SessionStore(target)) as store:
        notes = [e for _, e in store.get_all_events() if e["type"] == "file_note"]
        assert [note["others"] for note in notes] == [len(damaged)]
        assert store.load_job("job-1")["status"] == "completed"
        assert store.get_channel_messages("ops")[0]["content"] == "channel note"


def test_refuses_a_missing_source_and_an_existing_target(tmp_path):
    source = tmp_path / "s.kohakutr.v2"
    target = tmp_path / "s.kohakutr-v4"
    with pytest.raises(FileNotFoundError):
        migrate_v2(str(source), str(target))
    _build(source, 2, turns=2)
    target.write_bytes(b"taken")
    with pytest.raises(FileExistsError):
        migrate_v2(str(source), str(target))
    assert target.read_bytes() == b"taken"


def test_resume_path_migrates_and_a_failed_rewrite_leaves_no_target(
    tmp_path, monkeypatch
):
    assert MIGRATORS[(2, 4)] is migrate_v2 and MIGRATORS[(3, 4)] is migrate_v3
    source = tmp_path / "s.kohakutr.v2"
    before = _build(source, 2, turns=3)

    def broken(store, **_):
        raise OSError("disk full")

    with monkeypatch.context() as patched:
        patched.setattr(migrate_module, "convert_events", broken)
        with pytest.raises(RuntimeError, match="v2→v4 failed"):
            ensure_latest_version(source)
    assert not (tmp_path / "s.kohakutr-v4").exists()
    # Nothing of the abandoned copy is left behind.
    assert _session_files(tmp_path) == ["s.kohakutr.v2"]
    assert not list(tmp_path.glob("*.migrating*"))

    migrated = ensure_latest_version(source)
    assert migrated == tmp_path / "s.kohakutr-v4"
    store = SessionStore(migrated, read_only=True)
    try:
        assert store.get_events(AGENT) == before["events"]
    finally:
        store.close()
    # The migrated file is the newest one from either name.
    assert ensure_latest_version(source) == migrated
    assert ensure_latest_version(migrated) == migrated


async def _titles(path, new=None):
    """The titles of the Drives of the session at ``path``; adds ``new`` first."""
    store = SessionStore(path)
    try:
        repository = open_session_drive_repository(store)
        if new:
            owner = ActorRef("user", "me")
            request = CreateDriveRequest(
                kind="generic",
                title=new,
                scope_type="graph",
                scope_id="g",
                owner=owner,
                owner_scope="graph",
                created_by=owner,
            )
            await repository.create_drive(request, actor=owner, graph_id="g")
        return [drive.title for drive in await repository.list_drives(DriveQuery())]
    finally:
        store.close(update_status=False)


async def test_the_drives_of_a_session_move_to_the_new_version(tmp_path, monkeypatch):
    source = tmp_path / "s.kohakutr"
    _build(source, 2, turns=2)
    assert await _titles(source, new="keep watching") == ["keep watching"]
    place = copying.place

    def stop_before_the_session(copy, target):
        if target.name.endswith("-v4"):
            raise OSError("killed")
        place(copy, target)

    monkeypatch.setattr(copying, "place", stop_before_the_session)
    with pytest.raises(RuntimeError, match="killed"):
        ensure_latest_version(source)
    monkeypatch.undo()
    # What an interrupted attempt left does not stand in for later Drives.
    await _titles(source, new="added since")

    migrated = ensure_latest_version(source)
    assert migrated.name == "s.kohakutr-v4"
    kept = ["added since", "keep watching"]
    assert sorted(await _titles(migrated)) == kept
    assert sorted(await _titles(source)) == kept
    assert not list(tmp_path.glob(".*.migrating*"))


def test_a_copy_in_progress_is_not_a_session_file(tmp_path, monkeypatch):
    source = tmp_path / "s.kohakutr.v2"
    target = tmp_path / "s.kohakutr-v4"
    before = _build(source, 2, turns=3)
    seen = []

    def watched(module, name):
        real = getattr(module, name)

        def step(subject, *args, **options):
            # A listing taken mid-migration shows only the source.
            path = Path(getattr(subject, "path", subject))
            seen.append(
                (name, _session_files(tmp_path), is_session_file_name(path.name))
            )
            return real(subject, *args, **options)

        monkeypatch.setattr(module, name, step)

    watched(migrate_module, "convert_events")
    watched(migrate_module, "give_rows")
    watched(copying, "_seal")
    migrate_v2(str(source), str(target))
    assert seen == [
        ("convert_events", ["s.kohakutr.v2"], False),
        ("give_rows", ["s.kohakutr.v2"], False),
        ("_seal", ["s.kohakutr.v2"], False),
    ]
    # The finished file stands alone: no write-ahead data beside it.
    assert sorted(path.name for path in tmp_path.iterdir() if "v4" in path.name) == [
        "s.kohakutr-v4"
    ]
    assert not list(tmp_path.glob(".*.migrating*"))
    view = SessionReadView(target)
    try:
        events = [row for _, row in view.items("events", prefix=f"{AGENT}:e")]
    finally:
        view.close()
    assert events == before["events"]


def test_migration_reports_each_phase_and_its_row_count(tmp_path):
    source = tmp_path / "s.kohakutr.v2"
    _build(source, 2, turns=20)
    seen = []
    with progress_sink(lambda *report: seen.append(report)):
        migrate_v2(str(source), str(tmp_path / "s.kohakutr-v4"))
    phases = [report[0] for report in seen]
    assert phases[0] == "copying" and phases[-1] == "compacting"
    rows = [r for r in seen if r[0] == "migrating" and r[2] is not None]
    # First the events are counted, then the work on each conversation in hundredths.
    parts = [[]]
    for _, done, total in (report[:3] for report in rows):
        if parts[-1] and done <= parts[-1][-1][0]:
            parts.append([])
        parts[-1].append((done, total))
    assert len(parts) == 1 + 2
    for part in parts:
        [total] = {total for _, total in part}
        assert part[-1][0] == total > 20


def test_only_long_abandoned_copies_are_cleared(tmp_path):
    source = tmp_path / "s.kohakutr.v2"
    _build(source, 2, turns=2)
    stale = tmp_path / ".dead.migrating"
    stale_wal = tmp_path / ".dead.migrating-wal"
    recent = tmp_path / ".other.migrating"
    for path in (stale, stale_wal, recent):
        path.write_bytes(b"partial")
    old = time.time() - ABANDONED_SECONDS - 60
    os.utime(stale, (old, old))
    os.utime(stale_wal, (old, old))
    migrate_v2(str(source), str(tmp_path / "s.kohakutr-v4"))
    assert not stale.exists() and not stale_wal.exists()
    # Another migration may still be writing this one.
    assert recent.read_bytes() == b"partial"


def test_the_next_attempt_removes_what_a_killed_one_left(tmp_path, monkeypatch):
    source, target = tmp_path / "s.kohakutr.v2", tmp_path / "s.kohakutr-v4"
    _build(source, 2, turns=2)
    left = []

    def killed(store, **_):
        [copy] = tmp_path.glob(".*.migrating")
        left.append(copy.with_name(copy.name.replace("-", "-0", 1)))
        raise RuntimeError("killed")

    with monkeypatch.context() as scoped:
        scoped.setattr(migrate_module, "convert_events", killed)
        with pytest.raises(RuntimeError, match="killed"):
            migrate_v2(str(source), str(target))
    left.append(Path(f"{left[0]}-wal"))
    for path in left:
        path.write_bytes(b"partial")
    migrate_v2(str(source), str(target))
    assert target.exists() and not list(tmp_path.glob(".*.migrating*"))


def test_nothing_here_replaces_or_deletes_a_file_while_it_is_copied(
    tmp_path, monkeypatch
):
    source, target = tmp_path / "s.kohakutr.v2", tmp_path / "copy"
    _build(source, 2, turns=1)
    copy, admitted = copying.database_copy, []

    def meanwhile(*files):
        admitted.append(resource_gate.try_fast(source, eligible=True).lease)
        copy(*files)

    monkeypatch.setattr(copying, "database_copy", meanwhile)
    copying.copy_database(source, target)
    assert admitted == [None] and target.exists()
    after = resource_gate.try_fast(source, eligible=True).lease
    after.finish(source_released=True)


def test_a_disk_that_is_full_leaves_only_the_source(tmp_path, monkeypatch):
    source = tmp_path / "s.kohakutr.v2"
    _build(source, 2, turns=2)
    before = source.read_bytes()

    def full(_, building, *_options):
        for name in ("", "-journal"):
            Path(f"{building}{name}").write_bytes(b"partial")
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(copying, "database_copy", full)
    with pytest.raises(sqlite3.OperationalError, match="full"):
        migrate_v2(str(source), str(tmp_path / "s.kohakutr-v4"))
    assert source.read_bytes() == before
    assert not list(tmp_path.glob(".*.migrating*"))
    assert _session_files(tmp_path) == [source.name]


def test_a_disk_that_is_full_does_not_cost_a_conversation(tmp_path, monkeypatch):
    source = tmp_path / "s.kohakutr"
    before = _build(source, 3, turns=2)

    def full(self, agent, *_, **__):
        raise KohakuVaultError("SQLite error: database or disk is full")

    with monkeypatch.context() as patched:
        patched.setattr(Lines, "add", full)
        with pytest.raises(RuntimeError, match="full"):
            ensure_latest_version(source)
    assert _session_files(tmp_path) == [source.name]
    with closing(SessionStore(ensure_latest_version(source), read_only=True)) as store:
        assert _contents(store) == before


def test_a_copy_that_cannot_be_packed_is_used_as_it_is(tmp_path, monkeypatch, caplog):
    source = tmp_path / "s.kohakutr.v2"
    before = _build(source, 2, turns=3)
    real_connect = sqlite3.connect

    class Full(sqlite3.Connection):
        def execute(self, sql, *args):
            if sql.startswith("VACUUM"):
                Path(*args[0]).write_bytes(b"half")
                raise sqlite3.OperationalError("disk is full")
            return super().execute(sql, *args)

    def connect(*args, **kwargs):
        return real_connect(*args, factory=Full, **kwargs)

    monkeypatch.setattr(copying.sqlite3, "connect", connect)
    migrate_v2(str(source), str(tmp_path / "s.kohakutr-v4"))
    monkeypatch.undo()
    assert "was not compacted" in caplog.text
    assert _session_files(tmp_path) == ["s.kohakutr-v4", "s.kohakutr.v2"]
    assert not list(tmp_path.glob(".*.migrating*"))
    store = SessionStore(tmp_path / "s.kohakutr-v4", read_only=True)
    try:
        assert store.get_events(AGENT) == before["events"]
    finally:
        store.close()


@both
def test_the_new_file_has_small_pages_and_no_search_tables(tmp_path, version):
    source = tmp_path / "s.kohakutr"
    _build(source, version, turns=20)
    with closing(sqlite3.connect(source)) as db:
        db.execute("CREATE VIRTUAL TABLE fts USING fts5(content, value_ref UNINDEXED)")
        db.execute("CREATE TABLE fts_values (id INTEGER PRIMARY KEY, value BLOB)")
        db.execute("INSERT INTO fts VALUES ('some text', 1)")
        db.execute("CREATE TABLE notes_of_a_plugin (k)")
        db.commit()
    before = source.read_bytes()
    target = Path(ensure_latest_version(source))
    assert source.read_bytes() == before
    assert page_size(target) == SESSION_PAGE_SIZE
    with closing(sqlite3.connect(target)) as db:
        names = {row[0] for row in db.execute("SELECT name FROM sqlite_master")}
        (empty,) = db.execute("PRAGMA freelist_count").fetchone()
    assert not [name for name in names if name.startswith("fts")]
    assert "notes_of_a_plugin" in names
    assert empty == 0


def test_a_copy_that_needs_its_log_takes_no_place(tmp_path):
    finished, target = tmp_path / "copy.db", tmp_path / "s.kohakutr.v4"
    finished.write_bytes(b"most of it")
    Path(f"{finished}-wal").write_bytes(b"the rest")
    target.write_bytes(b"what was there")
    with pytest.raises(OSError, match="not written completely"):
        copying.place(finished, target)
    assert target.read_bytes() == b"what was there"
    assert Path(f"{finished}-wal").read_bytes() == b"the rest"


def test_a_target_that_appears_meanwhile_is_not_overwritten(tmp_path, monkeypatch):
    source = tmp_path / "s.kohakutr.v2"
    target = tmp_path / "s.kohakutr-v4"
    _build(source, 2, turns=2)
    seal = copying._seal

    def raced(path, packed):
        seal(path, packed)
        target.write_bytes(b"someone else's")

    monkeypatch.setattr(copying, "_seal", raced)
    with pytest.raises(FileExistsError):
        migrate_v2(str(source), str(target))
    assert target.read_bytes() == b"someone else's"
    assert not list(tmp_path.glob(".*.migrating*"))


def test_a_live_source_is_copied_with_its_buffered_events(tmp_path):
    source = tmp_path / "s.kohakutr.v2"
    _build(source, 2, turns=2)
    live = SessionStore(source)
    live._flush._every_n = 0
    live._flush._every_seconds = 0
    try:
        live.append_event(AGENT, "text", {"content": "still buffered"})
        migrate_v2(str(source), str(tmp_path / "s.kohakutr-v4"))
        expected = live.get_events(AGENT)
    finally:
        live.close(update_status=False)
    store = SessionStore(tmp_path / "s.kohakutr-v4", read_only=True)
    try:
        assert store.get_events(AGENT) == expected
        assert expected[-1]["content"] == "still buffered"
    finally:
        store.close()


@both
def test_every_conversation_gets_its_rows(tmp_path, version):
    source = tmp_path / "s.kohakutr"
    before = _build(source, version, turns=200)
    source_bytes = source.read_bytes()
    assert before["conversations"][AGENT][-1]["content"] == "last, of 2"

    target = ensure_latest_version(source)

    assert source.read_bytes() == source_bytes
    assert _session_files(tmp_path) == ["s.kohakutr", "s.kohakutr-v4"]
    store = SessionStore(target)
    try:
        assert _contents(store) == before
        assert store.meta["migrated_from"]["source_version"] == version
        assert sorted(store.lines.agents()) == [AGENT, "bob"]
        other = conversation_on(store, AGENT, {turn: 1 for turn in range(1, 201)})
        texts = [message["content"] for message in other["messages"]]
        for turn in range(1, 201):
            # What was asked, and the answer to it; the last one says more.
            asked = sum(f"turn {turn} searchable words" in text for text in texts)
            assert asked == (1 if turn == 200 else 2), turn
        # Nothing is left of the older form.
        assert not list(store.conversation.raw.keys())
        rows = [k for k in store.state.keys() if k.endswith(b":branch_snapshots")]
        assert rows == [b"team_note:a:branch_snapshots"]
        # What turns and branches share is there once.
        said = "turn 7 searchable words"
        held = [r for _, r in store.lines.heads(AGENT) if said in str(r["pieces"])]
        assert len(held) <= 1
    finally:
        store.close(update_status=False)


@both
def test_a_conversation_that_cannot_be_converted_is_told(
    tmp_path, monkeypatch, version
):
    source = tmp_path / "s.kohakutr"
    before = _build(source, version, turns=40)
    old = source.read_bytes()
    add = Lines.add

    def odd(self, agent, row):
        if agent == AGENT:
            raise ValueError("odd")
        return add(self, agent, row)

    with monkeypatch.context() as patched:
        patched.setattr(Lines, "add", odd)
        migrated = ensure_latest_version(source)
    assert source.read_bytes() == old
    with closing(SessionStore(migrated, read_only=True)) as store:
        *events, note = store.get_events(AGENT)
        assert events == before["events"]
        assert (note["type"], note["file"]) == ("file_note", str(source))
        assert store.load_conversation("bob") == before["conversations"]["bob"]
    assert ensure_latest_version(source) == migrated


@both
def test_a_tuple_and_a_number_that_is_none_are_no_difference(tmp_path, version):
    source = tmp_path / "s.kohakutr"
    store = SessionStore(source)
    store.init_meta("sess", "agent", "/p", "/w", [AGENT])
    store.meta["format_version"] = version
    odd = {"role": "user", "content": "x", "metadata": {"at": (1, 2)}}
    odd["metadata"]["score"] = float("nan")
    store.save_conversation(AGENT, [odd])
    store.close(update_status=False)
    with closing(SessionStore(ensure_latest_version(source), read_only=True)) as store:
        assert store.get_events(AGENT) == []
        [message] = store.load_conversation(AGENT)
        assert list(message["metadata"]["at"]) == [1, 2]


@both
def test_a_session_open_for_writing_keeps_its_format_until_it_is_closed(
    tmp_path, version
):
    source = tmp_path / "s.kohakutr"
    _build(source, version, turns=2)
    live = SessionStore(source, writer_lock=True)
    try:
        assert ensure_latest_version(source) == source
        assert _session_files(tmp_path) == ["s.kohakutr"]
        # What the run saves goes on in the form the file has.
        live.save_conversation("bob", [{"role": "user", "content": "during the run"}])
        assert live.conversation.raw["bob"]
        live.append_event(AGENT, "text", {"content": "last words"})
    finally:
        live.close(update_status=False)
    store = SessionStore(ensure_latest_version(source))
    try:
        assert store.path.endswith("-v4")
        assert store.load_conversation("bob")[0]["content"] == "during the run"
        assert store.get_events(AGENT)[-1]["content"] == "last words"
    finally:
        store.close(update_status=False)


def test_the_artifacts_and_marks_of_a_session_follow_it(tmp_path):
    source = tmp_path / "s.kohakutr"
    _build(source, 3, turns=2)
    mark = {"kind": "gem", "id": "g", "call": "c", "seen": [1]}
    store = SessionStore(source)
    store.write_artifact("pearls/one.html", b"<p>")
    store.meta["started_by"] = mark
    store.close(update_status=False)
    store = SessionStore(ensure_latest_version(source))
    try:
        assert (store.artifacts_dir / "pearls" / "one.html").read_bytes() == b"<p>"
        assert store.meta["started_by"] == mark
    finally:
        store.close(update_status=False)
    assert (tmp_path / "s.artifacts" / "pearls" / "one.html").exists()
