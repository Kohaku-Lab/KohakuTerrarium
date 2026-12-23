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
    ReconcileReport,
    _extract_text_preview,
    _first_user_input_preview,
    _has_vector_index,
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


# ── Preview extraction ────────────────────────────────────────────


class TestExtractTextPreview:
    def test_none(self):
        assert _extract_text_preview(None) == ""

    def test_string(self):
        assert _extract_text_preview("hello") == "hello"

    def test_string_truncated(self):
        out = _extract_text_preview("x" * 500, limit=10)
        assert len(out) == 10

    def test_list_text_parts(self):
        out = _extract_text_preview(
            [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]
        )
        assert "a" in out and "b" in out

    def test_list_with_image(self):
        out = _extract_text_preview(
            [{"type": "image_url"}, {"type": "text", "text": "ok"}]
        )
        assert "[image]" in out
        assert "ok" in out

    def test_list_with_image_alias(self):
        out = _extract_text_preview([{"type": "image"}])
        assert out == "[image]"

    def test_list_with_file_part(self):
        out = _extract_text_preview([{"type": "file"}])
        assert "[file]" in out

    def test_list_with_unknown_attachment(self):
        out = _extract_text_preview([{"type": "custom"}])
        assert "[custom]" in out

    def test_list_with_typeless_dict(self):
        out = _extract_text_preview([{}])
        assert "[attachment]" in out

    def test_list_with_bare_string(self):
        out = _extract_text_preview(["bare-string", {"type": "text", "text": "x"}])
        assert "bare-string" in out

    def test_dict_input(self):
        out = _extract_text_preview({"type": "text", "text": "hi"})
        assert "hi" in out

    def test_fallback_to_str(self):
        assert _extract_text_preview(42) == "42"


# ── Preview probe (uses a real SessionStore) ──────────────────────


class TestFirstUserInputPreview:
    def test_extracts_first_user_input(self, session_dir):
        _make_session(session_dir, "alice", preview_text="hello there")
        s = SessionStore(str(session_dir / "alice.kohakutr"))
        try:
            assert _first_user_input_preview(s) == "hello there"
        finally:
            s.close()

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

    def test_returns_empty_when_no_user_input(self, session_dir):
        path = session_dir / "empty.kohakutr"
        s = SessionStore(str(path))
        s.init_meta("sid", "agent", "", "", ["alice"])
        s.flush()
        s.close()
        s = SessionStore(str(path))
        try:
            assert _first_user_input_preview(s) == ""
        finally:
            s.close()

    def test_returns_empty_when_no_agent(self, session_dir):
        path = session_dir / "no_agent.kohakutr"
        s = SessionStore(str(path))
        # Pass an empty agent list — preview probe must short-circuit.
        s.init_meta("sid", "agent", "", "", [])
        s.flush()
        s.close()
        s = SessionStore(str(path))
        try:
            assert _first_user_input_preview(s) == ""
        finally:
            s.close()

    def test_swallows_load_meta_exception(self, monkeypatch):
        # Fake store whose load_meta raises — function must log + return "".
        class Boom:
            def load_meta(self):
                raise RuntimeError("meta corrupt")

        assert _first_user_input_preview(Boom()) == ""


# ── Vector index probe ───────────────────────────────────────────


class TestHasVectorIndex:
    def test_false_when_dim_missing(self, session_dir):
        _make_session(session_dir, "alice")
        s = SessionStore(str(session_dir / "alice.kohakutr"))
        try:
            assert _has_vector_index(s) is False
        finally:
            s.close()

    def test_true_when_dim_positive(self, session_dir):
        _make_session(session_dir, "alice")
        s = SessionStore(str(session_dir / "alice.kohakutr"))
        try:
            s.state.put("vec_dimensions", 384)
            assert _has_vector_index(s) is True
        finally:
            s.close()

    def test_false_for_non_int_dim(self, session_dir):
        _make_session(session_dir, "alice")
        s = SessionStore(str(session_dir / "alice.kohakutr"))
        try:
            s.state.put("vec_dimensions", "nope")
            assert _has_vector_index(s) is False
        finally:
            s.close()

    def test_false_for_zero_dim(self, session_dir):
        _make_session(session_dir, "alice")
        s = SessionStore(str(session_dir / "alice.kohakutr"))
        try:
            s.state.put("vec_dimensions", 0)
            assert _has_vector_index(s) is False
        finally:
            s.close()

    def test_swallows_state_exception(self):
        class Boom:
            class state:
                def __contains__(self, k):
                    raise RuntimeError("state corrupt")

        assert _has_vector_index(Boom()) is False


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

    def test_happy_path(self, session_dir):
        path = _make_session(session_dir, "alice", preview_text="hello there")
        entry = read_entry_from_disk(path)
        assert entry is not None
        assert entry.name == "alice"
        assert entry.preview == "hello there"
        assert entry.agents == ["alice"]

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

    def test_returns_none_when_reader_raises(self, tmp_path, monkeypatch):
        # Force ``SessionReadView`` construction to fail AFTER the
        # pre-open stat succeeds — exercises the outer ``except``
        # in ``read_entry_from_disk`` (the inner OSError catch
        # handles the pre-open stat failure).
        path = tmp_path / "x.kohakutr"
        path.write_bytes(b"x")  # stat() succeeds

        def boom(*a, **kw):
            raise RuntimeError("simulated read snapshot failure")

        monkeypatch.setattr(
            "kohakuterrarium.studio.persistence.session_index.reconcile.SessionReadView",
            boom,
        )
        out = read_entry_from_disk(path)
        assert out is None

    def test_returns_none_when_pre_open_stat_fails(self, tmp_path, monkeypatch):
        # The pre-open stat in ``read_entry_from_disk`` captures the
        # fingerprint before opening the read snapshot. If the stat
        # itself raises (file
        # vanished, permission denied), the function must return
        # ``None`` without proceeding to open the store.
        from kohakuterrarium.studio.persistence.session_index import (
            reconcile as reconcile_mod,
        )

        path = tmp_path / "x.kohakutr"
        path.write_bytes(b"x")

        from pathlib import Path as _P

        real_stat = _P.stat

        def _boom(self_path, *a, **k):
            if self_path == path:
                raise OSError("stat refused")
            return real_stat(self_path, *a, **k)

        monkeypatch.setattr(_P, "stat", _boom)
        out = reconcile_mod.read_entry_from_disk(path)
        assert out is None

    def test_read_sidecars_do_not_invalidate_session_fingerprint(self, tmp_path):
        path = tmp_path / "stable.kohakutr"
        path.write_bytes(b"database")
        timestamp = path.stat().st_mtime
        for suffix, contents in (("-wal", b""), ("-shm", b"read marks")):
            sidecar = Path(str(path) + suffix)
            sidecar.write_bytes(contents)
            os.utime(sidecar, (timestamp + 60, timestamp + 60))
        assert reconcile_mod._max_mtime_with_wal(path, fallback=timestamp) == timestamp

    def test_max_mtime_picks_newer_sidecar_in_reconcile_helper(self, tmp_path):
        # Happy path for the ``mt > best`` branch — WAL exists with a
        # mtime newer than the fallback, so the helper returns the
        # WAL's mtime.  Pairs with the unreadable-sidecar test below
        # which exercises the OSError continue branch.
        import os as _os

        from kohakuterrarium.studio.persistence.session_index import (
            reconcile as reconcile_mod,
        )

        main = tmp_path / "x.kohakutr"
        main.write_bytes(b"x")
        wal = tmp_path / "x.kohakutr-wal"
        wal.write_bytes(b"y")
        future = main.stat().st_mtime + 60
        _os.utime(wal, (future, future))
        out = reconcile_mod._max_mtime_with_wal(main, fallback=main.stat().st_mtime)
        assert out >= future - 1

    def test_max_mtime_skips_unreadable_sidecar_in_reconcile_helper(
        self, tmp_path, monkeypatch
    ):
        # The reconcile-module variant of ``_max_mtime_with_wal``
        # takes the main mtime as a precomputed fallback (one less
        # stat call in the hot loop).  Unreadable WAL/SHM sidecars
        # must be skipped without surfacing the OSError to the caller.
        import os as _os

        from kohakuterrarium.studio.persistence.session_index import (
            reconcile as reconcile_mod,
        )

        main = tmp_path / "x.kohakutr"
        main.write_bytes(b"x")
        wal = tmp_path / "x.kohakutr-wal"
        wal.write_bytes(b"y")
        real_stat = _os.stat

        def _flaky(path, *a, **k):
            if str(path).endswith("-wal"):
                raise OSError("sidecar stat failed")
            return real_stat(path, *a, **k)

        monkeypatch.setattr(reconcile_mod.os, "stat", _flaky)
        out = reconcile_mod._max_mtime_with_wal(main, fallback=42.0)
        # Sidecar failure swallowed → returns the fallback (no
        # sidecar mtime ever beat it because they all raised).
        assert out == 42.0


# ── reconcile ────────────────────────────────────────────────────


class TestReconcile:
    def test_noop_incremental_reconcile_does_not_log_info(
        self, idx, session_dir, monkeypatch
    ):
        _make_session(session_dir, "quiet")
        calls = []
        monkeypatch.setattr(
            reconcile_logger,
            "info",
            lambda *args, **kwargs: calls.append((args, kwargs)),
        )

        first = reconcile(idx, session_dir, full=False)
        assert first.read == 1
        assert len(calls) == 1

        calls.clear()
        second = reconcile(idx, session_dir, full=False)
        assert second.read == 0
        assert second.deleted == 0
        assert calls == []

    def test_empty_session_dir_returns_zero_report(self, idx, tmp_path):
        missing = tmp_path / "no-such-dir"
        report = reconcile(idx, missing, full=True)
        assert report == ReconcileReport(
            read=0, deleted=0, total=0, elapsed_ms=report.elapsed_ms
        )

    def test_bootstrap_full_picks_up_all_files(self, idx, session_dir):
        _make_session(session_dir, "alice")
        _make_session(session_dir, "bob")
        report = reconcile(idx, session_dir, full=True)
        assert report.read == 2
        assert report.deleted == 0
        assert report.total == 2
        assert idx.list().total == 2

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

    def test_incremental_skips_unchanged_files(self, idx, session_dir):
        _make_session(session_dir, "alice")
        reconcile(idx, session_dir, full=True)
        # Re-reconcile without touching disk → 0 reads.
        report = reconcile(idx, session_dir, full=False)
        assert report.read == 0
        assert report.total == 1

    def test_incremental_rereads_mtime_changed_file(
        self, idx, session_dir, monkeypatch
    ):
        path = _make_session(session_dir, "alice")
        reconcile(idx, session_dir, full=True)
        # Touch the file to bump its mtime.

        new_mtime = path.stat().st_mtime + 60
        import os

        os.utime(path, (new_mtime, new_mtime))
        report = reconcile(idx, session_dir, full=False)
        assert report.read == 1

    def test_drops_orphan_index_entries(self, idx, session_dir):
        path = _make_session(session_dir, "alice")
        reconcile(idx, session_dir, full=True)
        # Unlink file + sidecars.
        path.unlink()
        for sf in session_dir.glob("alice.kohakutr-*"):
            sf.unlink()
        report = reconcile(idx, session_dir, full=False)
        assert report.deleted == 1
        assert idx.list().total == 0

    def test_full_rescan_rereads_everything(self, idx, session_dir):
        _make_session(session_dir, "alice")
        _make_session(session_dir, "bob")
        reconcile(idx, session_dir, full=True)
        report = reconcile(idx, session_dir, full=True)
        # Both files re-read regardless of fingerprint.
        assert report.read == 2

    def test_workers_one_runs_serially(self, idx, session_dir):
        # Forces the serial branch in reconcile (workers=1).
        _make_session(session_dir, "alice")
        report = reconcile(idx, session_dir, full=True, workers=1)
        assert report.read == 1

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

    def test_stat_failure_is_skipped(self, idx, session_dir, monkeypatch):
        # An incremental reconcile where stat() fails on a known
        # file must not crash — just skip that file this round.
        path = _make_session(session_dir, "alice")
        reconcile(idx, session_dir, full=True)
        original_stat = Path.stat

        def flaky_stat(self_path, *args, **kw):
            if self_path == path:
                raise OSError("simulated stat fail")
            return original_stat(self_path, *args, **kw)

        monkeypatch.setattr(Path, "stat", flaky_stat)
        report = reconcile(idx, session_dir, full=False)
        # Was already indexed → skipped on stat fail; no re-read.
        assert report.read == 0

    def test_meta_last_reconcile_at_recorded(self, idx, session_dir):
        reconcile(idx, session_dir, full=True)
        ts = idx.meta_get("last_reconcile_at")
        assert isinstance(ts, float) and ts > 0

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
        new = Path(shutil.copy(old, f"{old}.v{FORMAT_VERSION}"))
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


class TestWorkerBudget:
    def test_descriptor_limit_bounds_workers(self, monkeypatch):
        monkeypatch.setattr(reconcile_mod.os, "cpu_count", lambda: 64)
        monkeypatch.setattr(reconcile_mod, "soft_fd_limit", lambda: 256)
        assert reconcile_mod._worker_budget() == 6

    def test_generous_limit_uses_fixed_cap(self, monkeypatch):
        monkeypatch.setattr(reconcile_mod.os, "cpu_count", lambda: 64)
        monkeypatch.setattr(reconcile_mod, "soft_fd_limit", lambda: 65536)
        assert reconcile_mod._worker_budget() == 8

    def test_cpu_count_bounds_workers(self, monkeypatch):
        monkeypatch.setattr(reconcile_mod.os, "cpu_count", lambda: 2)
        monkeypatch.setattr(reconcile_mod, "soft_fd_limit", lambda: 65536)
        assert reconcile_mod._worker_budget() == 2

    def test_unknown_limit_uses_fixed_cap(self, monkeypatch):
        monkeypatch.setattr(reconcile_mod.os, "cpu_count", lambda: 64)
        monkeypatch.setattr(reconcile_mod, "soft_fd_limit", lambda: None)
        assert reconcile_mod._worker_budget() == 8

    def test_tiny_limit_still_runs_one_reader(self, monkeypatch):
        monkeypatch.setattr(reconcile_mod.os, "cpu_count", lambda: 64)
        monkeypatch.setattr(reconcile_mod, "soft_fd_limit", lambda: 64)
        assert reconcile_mod._worker_budget() == 1

    def test_reconcile_pool_honours_budget(self, idx, session_dir, monkeypatch):
        for i in range(4):
            _make_session(session_dir, f"s{i}")
        sizes: list[int | None] = []
        real_executor = reconcile_mod.ThreadPoolExecutor

        class RecordingExecutor(real_executor):
            def __init__(self, max_workers=None, **kwargs):
                sizes.append(max_workers)
                super().__init__(max_workers=max_workers, **kwargs)

        monkeypatch.setattr(reconcile_mod, "ThreadPoolExecutor", RecordingExecutor)
        monkeypatch.setattr(reconcile_mod, "_worker_budget", lambda: 2)
        report = reconcile(idx, session_dir, full=True)
        assert report.read == 4
        assert idx.list().total == 4
        assert sizes == [2]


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


def test_listing_exchange_is_empty_when_the_snapshot_cannot_be_read():
    def boom(_agent):
        raise RuntimeError("closed")

    assert reconcile_mod._listing_exchange(boom, {"agents": ["a"]})["turn_count"] == 0
    assert reconcile_mod._listing_exchange(boom, {"agents": []})["last_user"] == ""
