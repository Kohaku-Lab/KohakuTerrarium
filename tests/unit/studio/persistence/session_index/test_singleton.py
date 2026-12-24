"""Unit tests for the ``session_index`` singleton + ``__init__`` glue."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import threading

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence import session_index as pkg
from kohakuterrarium.studio.persistence.session_index import reconcile as reconcile_mod
from kohakuterrarium.studio.sessions import index_hooks
from kohakuterrarium.studio.persistence.session_index import (
    ReconcileReport,
    close_session_index,
    get_session_index_default,
    sidecar_path_for,
)


@pytest.fixture(autouse=True)
def _reset_singleton():
    """Drop the module singleton between tests so each fixture sees
    a clean slate without inheriting another test's open sidecar."""
    pkg._reset_singleton_for_tests()
    yield
    pkg._reset_singleton_for_tests()


def _make_session(session_dir: Path, name: str, *, preview: str = "") -> Path:
    path = session_dir / f"{name}.kohakutr"
    s = SessionStore(str(path))
    try:
        s.init_meta(f"sid-{name}", "agent", "/p.yaml", "/w", [name])
        if preview:
            s.append_event(name, "user_input", {"content": preview})
        s.flush()
    finally:
        s.close()
    return path


def test_live_hook_attaches_during_bootstrap_without_stale_overwrite(
    tmp_path, monkeypatch
):
    path = _make_session(tmp_path, "alice", preview="old input")
    captured = threading.Event()
    release = threading.Event()
    original = reconcile_mod.read_entry_from_disk

    def paused_read(path):
        entry = original(path)
        captured.set()
        assert release.wait(10)
        return entry

    monkeypatch.setattr(reconcile_mod, "read_entry_from_disk", paused_read)
    store = None
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            scan = pool.submit(get_session_index_default, tmp_path)
            try:
                assert captured.wait(5)
                store = SessionStore(path)
                store.save_conversation(
                    "alice", [{"role": "user", "content": "new input"}]
                )
                attach = pool.submit(
                    index_hooks.attach, "bootstrap-alice", store, tmp_path
                )
                attach.result(timeout=5)
                index = pkg.open_session_index(tmp_path)
                assert index.get(path.name)["preview"] == "new input"
                assert not scan.done()
            finally:
                release.set()
            assert scan.result(timeout=5).get(path.name)["preview"] == "new input"
    finally:
        release.set()
        hook = index_hooks.registry().pop("bootstrap-alice", None)
        if hook is not None:
            hook.detach()
        if store is not None:
            store.close()
        close_session_index()


def test_failed_startup_retries_on_same_open_index(tmp_path, monkeypatch):
    path = _make_session(tmp_path, "alice", preview="retryable input")
    original = pkg._run_reconcile
    calls = []

    def fail_once(*args, **kwargs):
        calls.append(True)
        if len(calls) == 1:
            raise OSError("temporary directory failure")
        return original(*args, **kwargs)

    monkeypatch.setattr(pkg, "_run_reconcile", fail_once)
    try:
        index = get_session_index_default(tmp_path)
        assert index.count() == 0
        assert index.meta_get("bootstrap_completed") is None
        assert get_session_index_default(tmp_path) is index
        assert index.get(path.name)["preview"] == "retryable input"
        assert index.meta_get("bootstrap_completed") == "1"
    finally:
        close_session_index()


def test_ready_lookup_does_not_wait_for_explicit_refresh(tmp_path, monkeypatch):
    _make_session(tmp_path, "alice", preview="existing input")
    index = get_session_index_default(tmp_path)
    captured = threading.Event()
    release = threading.Event()
    original = reconcile_mod.read_entry_from_disk

    def paused_read(path):
        entry = original(path)
        captured.set()
        assert release.wait(10)
        return entry

    monkeypatch.setattr(reconcile_mod, "read_entry_from_disk", paused_read)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            scan = pool.submit(reconcile_mod.reconcile, index, tmp_path, full=True)
            try:
                assert captured.wait(5)
                assert (
                    pool.submit(get_session_index_default, tmp_path).result(1) is index
                )
            finally:
                release.set()
            assert scan.result(5).read == 1
    finally:
        close_session_index()


# ── Singleton ────────────────────────────────────────────────────


class TestSingleton:
    def test_file_uri_and_path_share_index(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        sdir = tmp_path / "sessions %20"
        sdir.mkdir()
        _make_session(sdir, "alice", preview="indexed via URI")
        uri_index = get_session_index_default(sdir.as_uri())
        assert uri_index is get_session_index_default(sdir)
        assert uri_index.get("alice.kohakutr")["preview"] == "indexed via URI"
        assert not (tmp_path / "file:").exists()

    def test_concurrent_directories_share_one_open_instance_per_directory(
        self, tmp_path
    ):
        directories = [tmp_path / "d1", tmp_path / "d2"]
        for directory in directories:
            directory.mkdir()
        requested = directories * 4
        barrier = threading.Barrier(len(requested))

        def open_index(directory):
            barrier.wait()
            return directory, get_session_index_default(directory)

        with ThreadPoolExecutor(max_workers=len(requested)) as executor:
            opened = list(executor.map(open_index, requested))

        for directory in directories:
            instances = [index for key, index in opened if key == directory]
            assert len({id(index) for index in instances}) == 1
            assert instances[0]._closed is False
        close_session_index()

    def test_restart_picks_up_new_sessions(self, tmp_path):
        # The scenario the user asked about: API server starts, listing
        # populates the sidecar.  Server stops.  Meanwhile, a CLI
        # ``kt run`` writes a brand-new ``.kohakutr`` to disk.  Server
        # starts again — the new session must appear in the next list
        # without a manual ``?refresh=true``.
        sdir = tmp_path / "s"
        sdir.mkdir()
        _make_session(sdir, "alice")
        idx1 = get_session_index_default(sdir)
        assert idx1.list().total == 1
        close_session_index()

        # Simulate cross-process activity while server was down.
        _make_session(sdir, "bob", preview="cli-created")

        # New server start: incremental reconcile picks bob up.
        idx2 = get_session_index_default(sdir)
        names = {r["name"] for r in idx2.list().rows}
        assert names == {"alice", "bob"}
        close_session_index()

    def test_restart_drops_externally_deleted_sessions(self, tmp_path):
        # Symmetric case: a session on disk is gone (user ran
        # ``rm`` or the file was deleted in another window).
        # Incremental reconcile on startup drops it.
        sdir = tmp_path / "s"
        sdir.mkdir()
        path = _make_session(sdir, "alice")
        idx1 = get_session_index_default(sdir)
        assert idx1.list().total == 1
        close_session_index()

        path.unlink()
        for sf in sdir.glob("alice.kohakutr-*"):
            sf.unlink()

        idx2 = get_session_index_default(sdir)
        assert idx2.list().total == 0
        close_session_index()

    def test_aborted_bootstrap_leaves_flag_unset(self, tmp_path, monkeypatch):
        sdir = tmp_path / "s"
        sdir.mkdir()
        _make_session(sdir, "alice")
        calls: list[bool] = []

        def aborted(instance, directory, *, full, on_read):
            calls.append(full)
            return ReconcileReport(
                read=0, deleted=0, total=0, elapsed_ms=0.0, aborted=True
            )

        monkeypatch.setattr(pkg, "_run_reconcile", aborted)
        idx = get_session_index_default(sdir)
        assert idx.meta_get("bootstrap_completed") != "1"
        assert calls == [True]
        close_session_index()

        # With the scan healthy again, the next start retries the full pass.
        monkeypatch.undo()
        idx2 = get_session_index_default(sdir)
        assert idx2.meta_get("bootstrap_completed") == "1"
        assert idx2.list().total == 1
        close_session_index()


class TestDefaultSessionDirResolver:

    def test_file_uri_env_does_not_mkdir_cwd_file_scheme(self, tmp_path, monkeypatch):
        cwd = tmp_path / "cwd"
        cwd.mkdir()
        named = tmp_path / "sessions"
        named.mkdir()
        monkeypatch.chdir(cwd)
        monkeypatch.setenv("KT_SESSION_DIR", named.resolve().as_uri())
        assert pkg._default_session_dir() == named
        idx = get_session_index_default(session_dir=None)
        assert idx.path == str(sidecar_path_for(named))
        assert not (cwd / "file:").exists()
        close_session_index()
