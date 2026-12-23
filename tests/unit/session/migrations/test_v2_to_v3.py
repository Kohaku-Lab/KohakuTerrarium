"""v2 to v3 migration against real session files."""

import os
import sqlite3
import time

import pytest

from kohakuterrarium.session.migrations import MIGRATORS, ensure_latest_version
from kohakuterrarium.session.migrations import v2_to_v3
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.viewer.paths import is_session_file_name
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest, DriveQuery
from kohakuterrarium.terrarium.drive.store.store import open_session_drive_repository
from kohakuterrarium.utils.progress import progress_sink

AGENT = "alice"
HEAVY = 200_000


def _session_files(folder):
    return sorted(
        p.name
        for p in folder.iterdir()
        if is_session_file_name(p.name) and not p.name.endswith(("-wal", "-shm"))
    )


def _build_v2(path, turns=40):
    store = SessionStore(path)
    store.init_meta("sess", "agent", "/p", "/w", [AGENT])
    store.meta["format_version"] = 2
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
    store.save_channel_message("ops", {"sender": AGENT, "content": "channel note"})
    store.save_job("job-1", {"status": "completed"})
    store.state["custom:key"] = {"kept": True}
    store.flush()
    snapshot = _contents(store)
    assert all(
        "pbn" not in row and "parent_branch_path" in row
        for row in store.events.raw.values()
    )
    store.close(update_status=False)
    return snapshot


def _contents(store):
    return {
        "events": store.get_events(AGENT),
        "keys": [key.decode() for key in store.events.keys()],
        "channel": store.get_channel_messages("ops"),
        "job": store.load_job("job-1"),
        "state": store.state.get("custom:key"),
        "search": sorted(hit["meta"]["event_id"] for hit in store.search("turn 7")),
        "max_id": store.global_max_event_id,
    }


def test_migrated_file_reads_the_same_and_stores_nodes(tmp_path):
    source = tmp_path / "s.kohakutr.v2"
    target = tmp_path / "s.kohakutr.v3"
    before = _build_v2(source, turns=300)
    source_bytes = source.read_bytes()

    v2_to_v3.migrate(str(source), str(target))

    assert source.read_bytes() == source_bytes
    # The freed space is returned, not left as empty pages.
    assert target.stat().st_size < source.stat().st_size * 0.8
    store = SessionStore(target)
    try:
        assert _contents(store) == before
        assert before["search"], "the search must have something to find"
        meta = store.load_meta()
        assert meta["format_version"] == 3
        assert meta["migrated_from"]["source_version"] == 2
        assert meta["migrated_from"]["migrated_from"] == str(source)
        assert meta["lineage"]["migration"]["migrator"] == "v2_to_v3"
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


def test_refuses_a_missing_source_and_an_existing_target(tmp_path):
    source = tmp_path / "s.kohakutr.v2"
    target = tmp_path / "s.kohakutr.v3"
    with pytest.raises(FileNotFoundError):
        v2_to_v3.migrate(str(source), str(target))
    _build_v2(source, turns=2)
    target.write_bytes(b"taken")
    with pytest.raises(FileExistsError):
        v2_to_v3.migrate(str(source), str(target))
    assert target.read_bytes() == b"taken"


def test_resume_path_migrates_and_a_failed_rewrite_leaves_no_target(
    tmp_path, monkeypatch
):
    assert MIGRATORS[(2, 3)] is v2_to_v3.migrate
    source = tmp_path / "s.kohakutr.v2"
    before = _build_v2(source, turns=3)

    def broken(target, lineage):
        raise OSError("disk full")

    with monkeypatch.context() as patched:
        patched.setattr(v2_to_v3, "_rewrite_events", broken)
        with pytest.raises(RuntimeError, match="v2→v3 failed"):
            ensure_latest_version(source)
    assert not (tmp_path / "s.kohakutr.v3").exists()
    # Nothing of the abandoned copy is left behind.
    assert _session_files(tmp_path) == ["s.kohakutr.v2"]
    assert not list(tmp_path.glob("*.migrating*"))

    migrated = ensure_latest_version(source)
    assert migrated == tmp_path / "s.kohakutr.v3"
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
    _build_v2(source, turns=2)
    assert await _titles(source, new="keep watching") == ["keep watching"]
    place = v2_to_v3._place

    def stop_before_the_session(copy, target):
        if target.name.endswith(".v3"):
            raise OSError("killed")
        place(copy, target)

    monkeypatch.setattr(v2_to_v3, "_place", stop_before_the_session)
    with pytest.raises(RuntimeError, match="killed"):
        ensure_latest_version(source)
    monkeypatch.undo()
    # What an interrupted attempt left does not stand in for later Drives.
    await _titles(source, new="added since")

    migrated = ensure_latest_version(source)
    assert migrated.name == "s.kohakutr.v3"
    kept = ["added since", "keep watching"]
    assert sorted(await _titles(migrated)) == kept
    assert sorted(await _titles(source)) == kept
    assert not list(tmp_path.glob(".*.migrating*"))


def test_a_copy_in_progress_is_not_a_session_file(tmp_path, monkeypatch):
    source = tmp_path / "s.kohakutr.v2"
    target = tmp_path / "s.kohakutr.v3"
    before = _build_v2(source, turns=3)
    seen = []
    steps = {name: getattr(v2_to_v3, name) for name in ("_rewrite_events", "_seal")}

    def watched(name):
        def step(path, *args):
            # A listing taken mid-migration shows only the source.
            seen.append(
                (name, _session_files(tmp_path), is_session_file_name(path.name))
            )
            return steps[name](path, *args)

        return step

    for name in steps:
        monkeypatch.setattr(v2_to_v3, name, watched(name))
    v2_to_v3.migrate(str(source), str(target))
    assert seen == [
        ("_rewrite_events", ["s.kohakutr.v2"], False),
        ("_seal", ["s.kohakutr.v2"], False),
    ]
    # The finished file stands alone: no write-ahead data beside it.
    assert sorted(path.name for path in tmp_path.iterdir() if "v3" in path.name) == [
        "s.kohakutr.v3"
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
    _build_v2(source, turns=20)
    seen = []
    with progress_sink(lambda *report: seen.append(report)):
        v2_to_v3.migrate(str(source), str(tmp_path / "s.kohakutr.v3"))
    phases = [report[0] for report in seen]
    assert phases[0] == "copying" and phases[-1] == "compacting"
    rows = [report for report in seen if report[0] == "migrating"]
    done = [report[1] for report in rows]
    assert done == sorted(done) and len(set(done)) == len(done)
    # The last report covers every row.
    assert rows[-1][1] == rows[-1][2] > 20


def test_only_long_abandoned_copies_are_cleared(tmp_path):
    source = tmp_path / "s.kohakutr.v2"
    _build_v2(source, turns=2)
    stale = tmp_path / ".dead.migrating"
    stale_wal = tmp_path / ".dead.migrating-wal"
    recent = tmp_path / ".other.migrating"
    for path in (stale, stale_wal, recent):
        path.write_bytes(b"partial")
    old = time.time() - v2_to_v3.ABANDONED_SECONDS - 60
    os.utime(stale, (old, old))
    os.utime(stale_wal, (old, old))
    v2_to_v3.migrate(str(source), str(tmp_path / "s.kohakutr.v3"))
    assert not stale.exists() and not stale_wal.exists()
    # Another migration may still be writing this one.
    assert recent.read_bytes() == b"partial"


def test_a_file_that_frees_little_is_not_compacted(tmp_path, monkeypatch):
    source = tmp_path / "s.kohakutr.v2"
    before = _build_v2(source, turns=3)
    statements = []
    real_connect = sqlite3.connect

    class Watched(sqlite3.Connection):
        def execute(self, sql, *args):
            statements.append(sql)
            return super().execute(sql, *args)

    def connect(*args, **kwargs):
        return real_connect(*args, factory=Watched, **kwargs)

    monkeypatch.setattr(v2_to_v3.sqlite3, "connect", connect)
    v2_to_v3.migrate(str(source), str(tmp_path / "s.kohakutr.v3"))
    monkeypatch.undo()
    assert "VACUUM" not in statements
    assert "PRAGMA wal_checkpoint(TRUNCATE)" in statements
    store = SessionStore(tmp_path / "s.kohakutr.v3", read_only=True)
    try:
        assert store.get_events(AGENT) == before["events"]
    finally:
        store.close()


def test_a_target_that_appears_meanwhile_is_not_overwritten(tmp_path, monkeypatch):
    source = tmp_path / "s.kohakutr.v2"
    target = tmp_path / "s.kohakutr.v3"
    _build_v2(source, turns=2)
    seal = v2_to_v3._seal

    def raced(path, freed):
        seal(path, freed)
        target.write_bytes(b"someone else's")

    monkeypatch.setattr(v2_to_v3, "_seal", raced)
    with pytest.raises(FileExistsError):
        v2_to_v3.migrate(str(source), str(target))
    assert target.read_bytes() == b"someone else's"
    assert not list(tmp_path.glob(".*.migrating*"))


def test_a_live_source_is_copied_with_its_buffered_events(tmp_path):
    source = tmp_path / "s.kohakutr.v2"
    _build_v2(source, turns=2)
    live = SessionStore(source)
    live._flush._every_n = 0
    live._flush._every_seconds = 0
    try:
        live.append_event(AGENT, "text", {"content": "still buffered"})
        v2_to_v3.migrate(str(source), str(tmp_path / "s.kohakutr.v3"))
        expected = live.get_events(AGENT)
    finally:
        live.close(update_status=False)
    store = SessionStore(tmp_path / "s.kohakutr.v3", read_only=True)
    try:
        assert store.get_events(AGENT) == expected
        assert expected[-1]["content"] == "still buffered"
    finally:
        store.close()
