"""Unit tests for ``session_index.reconcile`` — every code path."""

import errno
import os
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from contextlib import closing
from pathlib import Path

import pytest

import kohakuterrarium.studio.persistence.session_index.reconcile as reconcile_mod
from kohakuterrarium.session.files import session_key
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.studio.persistence.session_index.reconcile import (
    _first_user_input_preview,
    logger as reconcile_logger,
    read_entry_from_disk,
    reconcile,
)
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.utils.file.look import file_key


@pytest.fixture
def session_dir(tmp_path):
    d = tmp_path / "sessions"
    d.mkdir()
    return d


@pytest.fixture
def idx(tmp_path):
    side = tmp_path / ".kt-index.kvault"
    i = SessionIndex(side)
    try:
        yield i
    finally:
        i.close()


def _make_session(
    session_dir: Path,
    name: str,
    *,
    agent: str = "alice",
    preview_text: str = "hello world",
    config_type: str = "agent",
) -> Path:
    path = session_dir / f"{name}.kohakutr"
    s = SessionStore(str(path))
    try:
        s.init_meta("sid-" + name, config_type, "/p/cfg.yaml", "/w", [agent])
        if preview_text:
            s.append_event(agent, "user_input", {"content": preview_text})
        s.flush()
    finally:
        s.close()
    return path


@pytest.mark.parametrize("action", ["delete", "clear", "close"])
def test_scan_does_not_undo_mutations_or_outlive_close(
    idx, session_dir, monkeypatch, action
):
    path = _make_session(session_dir, "alice")
    captured = threading.Event()
    release = threading.Event()
    original = reconcile_mod.read_entry_from_disk

    def paused_read(path):
        entry = original(path)
        captured.set()
        assert release.wait(10)
        return entry

    monkeypatch.setattr(reconcile_mod, "read_entry_from_disk", paused_read)
    with ThreadPoolExecutor(max_workers=2) as pool:
        scan = pool.submit(reconcile, idx, session_dir, full=True, workers=1)
        closing = None
        try:
            assert captured.wait(5)
            if action == "delete":
                path.unlink()
                assert not idx.delete(path.name)
            elif action == "clear":
                idx.clear()
            else:
                closing = pool.submit(idx.close)
                with pytest.raises(TimeoutError):
                    closing.result(timeout=0.1)
        finally:
            release.set()
        assert scan.result(timeout=5).read == 1
        if closing is not None:
            closing.result(timeout=5)
            with pytest.raises(RuntimeError, match="closed"):
                reconcile(idx, session_dir)
        else:
            assert idx.count() == 0


def test_scan_does_not_delete_session_created_after_directory_walk(
    idx, session_dir, monkeypatch
):
    captured = threading.Event()
    release = threading.Event()
    original = reconcile_mod.session_file_groups

    def paused_walk(directory):
        paths = original(directory)
        captured.set()
        assert release.wait(10)
        return paths

    monkeypatch.setattr(reconcile_mod, "session_file_groups", paused_walk)
    with ThreadPoolExecutor(max_workers=1) as pool:
        scan = pool.submit(reconcile, idx, session_dir)
        try:
            assert captured.wait(5)
            path = _make_session(session_dir, "new", preview_text="newly registered")
            idx.upsert(read_entry_from_disk(path))
        finally:
            release.set()
        scan.result(timeout=5)
    assert idx.get(path.name)["preview"] == "newly registered"
    assert idx.list(search="registered").total == 1


# ── Preview probe (uses a real SessionStore) ──────────────────────


class TestFirstUserInputPreview:

    def test_preview_does_not_read_history_after_first_nonempty_input(
        self, session_dir, monkeypatch
    ):
        with closing(SessionStore(session_dir / "long.kohakutr")) as store:
            store.init_meta("sid", "agent", "", "", ["alice"])
            store.append_event("worker", "user_input", {"content": "other agent"})
            store.append_event("alice", "user_input", {"content": ""})
            store.append_event("alice", "text", {"content": "before input"})
            store.append_event("alice", "user_input", {"content": "first input"})
            tail_keys = set()
            for _ in range(100):
                key, _ = store.append_event(
                    "alice", "tool_result", {"output": "x" * 32768}
                )
                tail_keys.add(key)
            store.flush()
            reads = set()
            vault_type = type(store.events)
            original_get = vault_type.__getitem__

            def record_read(vault, key):
                if vault is store.events:
                    reads.add(key.decode() if isinstance(key, bytes) else key)
                return original_get(vault, key)

            monkeypatch.setattr(vault_type, "__getitem__", record_read)
            assert _first_user_input_preview(store) == "first input"
            assert reads.isdisjoint(tail_keys)

    def test_preview_observes_rewritten_input_and_primary_agent(self, session_dir):
        with closing(SessionStore(session_dir / "edited.kohakutr")) as store:
            store.init_meta("sid", "agent", "", "", ["alice", "bob"])
            key, _ = store.append_event("alice", "user_input", {"content": "original"})
            store.append_event("bob", "user_input", {"content": "second agent"})
            assert _first_user_input_preview(store) == "original"
            event = store.events[key]
            store.events[key] = {**event, "content": "edited"}
            assert _first_user_input_preview(store) == "edited"
            store.meta["agents"] = ["bob", "alice"]
            assert _first_user_input_preview(store) == "second agent"


# ── read_entry_from_disk ─────────────────────────────────────────


class TestReadEntryFromDisk:
    def test_corrupt_optional_rows_do_not_hide_readable_session(self, session_dir):
        path = session_dir / "partial.kohakutr"
        with closing(SessionStore(path)) as store:
            store.init_meta("sid", "agent", "", "", ["alice"])
            key, _ = store.append_event("alice", "text", {"content": "damaged"})
            invalid_json = (
                bytes([0x89, 0x4B, 1, 3, 0, 0, 0, 0, 0x56, 0x4B]) + b"not-json"
            )
            store.events[key] = invalid_json
            store.meta["optional"] = invalid_json
            store.state["vec_dimensions"] = invalid_json
            store.append_event("alice", "user_input", {"content": "still readable"})
            store.flush()
            entry = read_entry_from_disk(path)
            assert entry is not None
            assert entry.preview == "still readable"
            assert entry.has_vector_index is False

    def test_index_read_does_not_write_live_session_wal(self, session_dir):
        path = session_dir / "live.kohakutr"
        with closing(SessionStore(path)) as store:
            store.init_meta("sid", "agent", "", "", ["alice"])
            store.append_event("alice", "user_input", {"content": "WAL-only input"})
            store.state["vec_dimensions"] = 384
            store.flush()
            wal = Path(str(path) + "-wal")
            before = (path.read_bytes(), wal.read_bytes(), wal.stat().st_mtime_ns)
            entry = read_entry_from_disk(path)
            assert entry is not None
            assert entry.preview == "WAL-only input"
            assert entry.has_vector_index
            assert (
                path.read_bytes(),
                wal.read_bytes(),
                wal.stat().st_mtime_ns,
            ) == before

    def test_store_still_opening_is_skipped_quietly_and_retried_later(
        self, session_dir, monkeypatch
    ):
        path = session_dir / "opening.kohakutr"
        _make_session(session_dir, "opening")
        warnings = []
        monkeypatch.setattr(
            reconcile_logger, "warning", lambda *a, **k: warnings.append(a)
        )
        outcome = {}
        real_open = SessionStore._open_tables

        def open_and_read(self):
            outcome["entry"] = read_entry_from_disk(path)
            real_open(self)

        monkeypatch.setattr(SessionStore, "_open_tables", open_and_read)
        with closing(SessionStore(path)):
            pass
        assert outcome["entry"] is None
        assert warnings == []
        assert read_entry_from_disk(path) is not None

    def test_returns_none_for_nonexistent(self, tmp_path):
        entry = read_entry_from_disk(tmp_path / "ghost.kohakutr")
        assert entry is None
        assert not (tmp_path / "ghost.kohakutr").exists()


# ── reconcile ────────────────────────────────────────────────────


class TestReconcile:

    def test_a_session_begun_in_a_channel_is_listed_by_what_was_said(
        self, idx, session_dir
    ):
        heading = "[Channel 'design' from human, id ae2b5f]: "
        path = _make_session(session_dir, "map", preview_text="")
        with closing(SessionStore(path)) as store:
            store.meta["summary"] = {"text": heading + "Morning", "source": "heuristic"}
            store.save_conversation(
                "alice", [{"role": "user", "content": f"{heading}Morning all."}]
            )
        reconcile(idx, session_dir, full=True)
        (row,) = idx.list().rows
        assert row["summary"] == "Morning"
        assert row["preview"] == row["last_user"] == "Morning all."
        assert idx.list(search="morning").total == 1
        assert idx.list(search="ae2b5f").total == 0

    def test_read_failure_is_skipped(self, idx, session_dir, monkeypatch):
        _make_session(session_dir, "alice")

        # Force read_entry_from_disk to return None for every file.
        # Use the dotted-string form because the package ``__init__``
        # re-exports ``reconcile`` and shadows the submodule attribute
        # on ``session_index``.
        monkeypatch.setattr(
            "kohakuterrarium.studio.persistence.session_index.reconcile.read_entry_from_disk",
            lambda p: None,
        )
        report = reconcile(idx, session_dir, full=True)
        # File was attempted but no entry inserted.
        assert report.read == 1
        assert idx.list().total == 0

    def test_a_pass_that_finds_nothing_new_writes_nothing(self, idx, session_dir):
        _make_session(session_dir, "alice")
        reconcile(idx, session_dir)
        idx.meta_put("last_reconcile_at", 1.0)
        assert reconcile(idx, session_dir).read == 0
        assert idx.meta_get("last_reconcile_at") == 1.0
        _make_session(session_dir, "bob")
        assert reconcile(idx, session_dir).read == 1
        assert idx.meta_get("last_reconcile_at") > 1.0

    def test_the_file_of_a_running_session_is_left_to_it(self, idx, session_dir):
        alice = _make_session(session_dir, "alice")
        _make_session(session_dir, "bob")
        running = {file_key(alice)}
        assert reconcile(idx, session_dir, running=running).read == 1
        assert idx.names() == {"bob"}
        assert reconcile(idx, session_dir).read == 1
        assert idx.names() == {"alice", "bob"}
        # Left out, it still counts as there.
        assert reconcile(idx, session_dir, running=running).deleted == 0
        assert idx.names() == {"alice", "bob"}

    def test_a_running_session_is_left_alone_in_whichever_file_it_is(
        self, idx, session_dir
    ):
        old = _make_session(session_dir, "alice")
        new = Path(shutil.copy(old, f"{old}-v{FORMAT_VERSION}"))
        for running in ({session_key(old)}, {session_key(new)}):
            assert reconcile(idx, session_dir, running=running).read == 0
        assert reconcile(idx, session_dir).read == 1
        assert idx.all_filenames() == [new.name]

    def test_what_an_open_session_wrote_is_read_from_beside_its_file(
        self, idx, session_dir
    ):
        path = _make_session(session_dir, "alice")
        reconcile(idx, session_dir)
        store = SessionStore(str(path))
        try:
            store.meta["name"] = "Renamed"
            store.flush()
            assert reconcile(idx, session_dir).read == 1
            assert idx.get(path.name)["title"] == "Renamed"
        finally:
            store.close()

    def test_scan_failure_leaves_index_untouched(self, idx, session_dir, monkeypatch):
        _make_session(session_dir, "alice")
        reconcile(idx, session_dir, full=True)
        stamp_before = idx.meta_get("last_reconcile_at")
        real_scandir = os.scandir

        def _exhausted(path=".", *args, **kwargs):
            if Path(path) == session_dir:
                raise OSError(errno.EMFILE, "Too many open files")
            return real_scandir(path, *args, **kwargs)

        monkeypatch.setattr(os, "scandir", _exhausted)
        report = reconcile(idx, session_dir, full=False)
        assert report.aborted is True
        assert report.deleted == 0
        assert report.read == 0
        assert report.total == 1
        assert idx.list().total == 1
        assert idx.meta_get("last_reconcile_at") == stamp_before


# ── worker budget ─────────────────────────────────────────────────


@pytest.mark.parametrize("limit, readers", [(None, 2), (65536, 2), (64, 1)])
def test_a_low_descriptor_limit_leaves_one_reader(monkeypatch, limit, readers):
    monkeypatch.setattr(reconcile_mod.os, "cpu_count", lambda: 64)
    monkeypatch.setattr(reconcile_mod, "soft_fd_limit", lambda: limit)
    assert reconcile_mod._worker_budget() == readers


def test_listing_preview_prefers_latest_snapshot_user_message(session_dir):
    path = session_dir / "recent.kohakutr"
    with closing(SessionStore(path)) as store:
        store.init_meta("sid", "agent", "", "", ["alice"])
        store.append_event("alice", "user_input", {"content": "hello"})
        store.save_conversation(
            "alice",
            [
                {"role": "user", "content": "hello"},
                {"role": "user", "content": "Investigate rendering race"},
                {"role": "assistant", "content": "Working"},
                {
                    "role": "user",
                    "content": "tool output",
                    "metadata": {"kind": "tool_results"},
                },
            ],
        )
        store.flush()
    assert read_entry_from_disk(path).preview == "Investigate rendering race"


@pytest.mark.parametrize(
    "snapshot",
    [
        [],
        [{"role": "assistant", "content": "done"}],
        [{"role": "user", "content": "feedback", "metadata": {"kind": "tool_results"}}],
    ],
)
def test_cleared_snapshot_does_not_resurrect_old_prompt(session_dir, snapshot):
    path = session_dir / "cleared.kohakutr"
    with closing(SessionStore(path)) as store:
        store.init_meta("sid", "agent", "", "", ["alice"])
        store.append_event("alice", "user_input", {"content": "deleted prompt"})
        store.save_conversation("alice", snapshot)
        store.flush()
        assert (
            reconcile_mod._listing_preview(
                store, store.load_meta(), store.load_conversation
            )
            == ""
        )
    assert read_entry_from_disk(path).preview == ""


@pytest.mark.parametrize(
    "snapshot, expected",
    [
        (None, None),
        ("not json", None),
        ({"unexpected": []}, None),
        ('{"messages": [{"role": "user", "content": "JSON prompt"}]}', "JSON prompt"),
        (
            [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Read this"},
                        {"type": "image_url", "image_url": {"url": "data:secret"}},
                    ],
                },
                {"role": "user", "content": "  "},
            ],
            "Read this [image]",
        ),
        ([None, {"role": "user", "content": "x" * 250}], "x" * 200),
    ],
)
def test_snapshot_preview_compatibility(snapshot, expected):
    assert reconcile_mod._snapshot_user_preview(snapshot) == expected


def _labelled_session(session_dir: Path) -> Path:
    path = session_dir / "labelled.kohakutr"
    with closing(SessionStore(path)) as store:
        store.init_meta("sid", "terrarium", "", "", ["worker", "root"])
        store.meta["name"] = "Nightly triage"
        store.meta["summary"] = {"text": "Triaging flaky CI jobs", "source": "llm"}
        store.meta["lifecycle"] = {"live": False, "stop_reason": "user"}
        store.save_conversation(
            "worker", [{"role": "user", "content": "worker-only prompt"}]
        )
        store.save_conversation(
            "root",
            [
                {"role": "user", "content": "Look at the CI board"},
                {"role": "assistant", "content": "Three jobs are red."},
                {"role": "user", "content": "Retry the windows job"},
                {"role": "assistant", "content": "Retried; windows is green."},
            ],
        )
        store.flush()
    return path


def test_entry_carries_title_summary_lifecycle_and_primary_exchange(session_dir):
    entry = read_entry_from_disk(_labelled_session(session_dir))
    assert (entry.title, entry.summary, entry.summary_source) == (
        "Nightly triage",
        "Triaging flaky CI jobs",
        "llm",
    )
    assert (entry.last_user, entry.last_reply, entry.turn_count) == (
        "Retry the windows job",
        "Retried; windows is green.",
        2,
    )
    assert entry.lifecycle == {"live": False, "stop_reason": "user"}
    assert entry.to_listing_dict()["stop_reason"] == "user"
    assert entry.preview == "worker-only prompt"


def test_listing_rows_search_the_new_text_and_judge_stop_reason(idx, session_dir):
    _labelled_session(session_dir)
    _make_session(session_dir, "plain", preview_text="unrelated")
    reconcile(idx, session_dir, full=True, workers=1)
    assert idx.list(search="board").rows == []
    for query in ("triage", "flaky", "windows", "retry"):
        rows = idx.list(search=query).rows
        assert [r["filename"] for r in rows] == ["labelled.kohakutr"], query
    row = idx.get("labelled.kohakutr")
    assert (row["title"], row["stop_reason"]) == ("Nightly triage", "user")
    assert idx.get("plain.kohakutr")["stop_reason"] is None
