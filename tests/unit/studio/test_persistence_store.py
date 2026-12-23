"""Unit tests for :mod:`kohakuterrarium.studio.persistence.store`.

The legacy in-memory listing helpers (``build_session_index`` /
``get_session_index`` / ``session_stats`` / ``_read_session_entry`` /
``_extract_text_preview`` / ``_max_mtime``) have been removed in
favour of the sidecar at :mod:`studio.persistence.session_index`.
Those code paths are covered by the test suite under
``tests/unit/studio/persistence/session_index/``.  What remains
here is the per-session filesystem + history surface that this
module still owns: ``_session_dir`` resolution, ``disk_usage``,
path helpers, ``session_targets`` / ``session_history_payload``,
``delete_session_files``.
"""

from pathlib import Path

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence import store as store_mod
from kohakuterrarium.studio.sessions.live import live_sessions
from kohakuterrarium.utils.config_dir import config_dir

# ── _session_dir ──────────────────────────────────────────────


class TestSessionDir:
    def test_resolves_under_the_live_config_dir(self, monkeypatch, tmp_path):
        # HOME is redirected after import (conftest): an unreplaced default must
        # still resolve under config_dir(), never the import-time home.
        monkeypatch.delenv("KT_SESSION_DIR", raising=False)
        assert store_mod._session_dir() == config_dir() / "sessions"
        replaced = tmp_path / "pinned"
        monkeypatch.setattr(store_mod, "_SESSION_DIR", replaced)
        assert store_mod._session_dir() == replaced

    def test_file_uri_env_is_the_named_directory(self, monkeypatch, tmp_path):
        cwd = tmp_path / "cwd"
        cwd.mkdir()
        monkeypatch.chdir(cwd)
        named = tmp_path / "sessions"
        monkeypatch.setenv("KT_SESSION_DIR", named.resolve().as_uri())
        out = store_mod._session_dir()
        assert out == named.resolve()
        assert not (cwd / "file:").exists()


# ── shared helper ────────────────────────────────────────────


def _make_session(tmp_path, name="alice", agent="alice", meta_extra=None):
    path = tmp_path / f"{name}.kohakutr"
    s = SessionStore(str(path))
    try:
        s.init_meta("sess", "agent", "/p", "/w", [agent])
        if meta_extra:
            for k, v in meta_extra.items():
                s.meta[k] = v
        s.append_event(agent, "user_input", {"content": "hello"})
        s.flush()
    finally:
        s.close()
    return path


# ── disk_usage ────────────────────────────────────────────────


class TestDiskUsage:
    def test_missing_dir(self, tmp_path, monkeypatch):
        monkeypatch.setattr(store_mod, "_SESSION_DIR", tmp_path / "no-such")
        out = store_mod.disk_usage()
        assert out["count"] == 0
        assert out["session_bytes"] == 0
        assert out["artifacts_bytes"] == 0
        assert out["total_bytes"] == 0

    def test_with_sessions(self, tmp_path, monkeypatch):
        path = _make_session(tmp_path)
        monkeypatch.setattr(store_mod, "_SESSION_DIR", tmp_path)
        out = store_mod.disk_usage()
        # Exactly one canonical session was written; total_bytes counts
        # the session file plus its sidecars (>= the main file size).
        assert out["count"] == 1
        assert out["session_bytes"] >= path.stat().st_size > 0
        assert out["artifacts_bytes"] == 0
        assert out["total_bytes"] == out["session_bytes"]

    def test_artifacts_are_counted_separately_even_without_a_session(
        self, tmp_path, monkeypatch
    ):
        path = _make_session(tmp_path)
        media = tmp_path / "alice.artifacts" / "generated_videos" / "clip.mp4"
        media.parent.mkdir(parents=True)
        media.write_bytes(b"video-bytes")
        retained = tmp_path / "deleted.artifacts" / "generated_images" / "image.png"
        retained.parent.mkdir(parents=True)
        retained.write_bytes(b"image")
        monkeypatch.setattr(store_mod, "_SESSION_DIR", tmp_path)

        out = store_mod.disk_usage()

        assert out["count"] == 1
        assert out["session_bytes"] >= path.stat().st_size
        assert out["artifacts_bytes"] == len(b"video-bytes") + len(b"image")
        assert out["total_bytes"] == out["session_bytes"] + out["artifacts_bytes"]


# ── resolve_session_path_default / all_versions_for_session_default ─


class TestPathHelpers:
    def test_resolve(self, tmp_path, monkeypatch):
        path = _make_session(tmp_path)
        monkeypatch.setattr(store_mod, "_SESSION_DIR", tmp_path)
        out = store_mod.resolve_session_path_default("alice")
        assert out == path

    def test_all_versions(self, tmp_path, monkeypatch):
        path = _make_session(tmp_path)
        monkeypatch.setattr(store_mod, "_SESSION_DIR", tmp_path)
        out = store_mod.all_versions_for_session_default("alice")
        # The single saved session file is the only version.
        assert out == [path]


# ── session_targets ────────────────────────────────────────────


class TestSessionTargets:
    def test_uses_meta_agents(self, tmp_path):
        path = _make_session(tmp_path)
        s = SessionStore(str(path))
        try:
            meta = s.load_meta()
            out = store_mod.session_targets(s, meta)
            assert "alice" in out
        finally:
            s.close()

    def test_meta_with_channels(self, tmp_path):
        path = _make_session(
            tmp_path,
            meta_extra={"terrarium_channels": [{"name": "chat"}, {"name": "ops"}]},
        )
        s = SessionStore(str(path))
        try:
            meta = s.load_meta()
            out = store_mod.session_targets(s, meta)
            assert "ch:chat" in out
            assert "ch:ops" in out
        finally:
            s.close()


# ── session_history_payload ────────────────────────────────────


class TestSessionHistoryPayload:
    def test_channel_target(self, tmp_path):
        path = _make_session(tmp_path)
        s = SessionStore(str(path))
        try:
            s.save_channel_message("ch1", {"sender": "alice", "content": "hi"})
            s.flush()
            out = store_mod.session_history_payload(s, "ch:ch1")
            assert out["target"] == "ch:ch1"
            assert out["events"][0]["type"] == "channel_message"
        finally:
            s.close()

    def test_agent_target(self, tmp_path):
        path = _make_session(tmp_path)
        s = SessionStore(str(path))
        try:
            slips = {"slips": [[0, "for the model"]], "turn_index": 1}
            s.save_conversation(
                "alice", [{"role": "user", "content": "typed", "metadata": slips}]
            )
            out = store_mod.session_history_payload(s, "alice")
            assert out["target"] == "alice"
            assert "events" in out
            assert out["messages"] == [
                {"role": "user", "content": "typed", "metadata": {"turn_index": 1}}
            ]
        finally:
            s.close()

    def test_saved_read_synthesizes_interrupted_for_unfinished_job(self, tmp_path):
        # Saved read (no ``live_job_ids``): an unfinished sub-agent job
        # is a genuinely dead in-flight job → the payload carries a
        # synthetic ``interrupted`` terminal so replay doesn't leave it
        # stuck "running".
        path = tmp_path / "s.kohakutr"
        s = SessionStore(str(path))
        try:
            s.init_meta("sess", "agent", "/p", "/w", ["alice"])
            s.append_event(
                "alice", "subagent_call", {"name": "explore", "job_id": "j1"}
            )
            s.flush()
            out = store_mod.session_history_payload(s, "alice")
            terminals = [e for e in out["events"] if e.get("type") == "subagent_result"]
            assert terminals, "saved read must synthesise the interrupted terminal"
            assert all(e.get("_synthetic_resume") for e in terminals)
            assert all(e.get("job_id") == "j1" for e in terminals)
        finally:
            s.close()

    def test_live_read_keeps_running_job_terminal_free(self, tmp_path):
        # Live read (job id in ``live_job_ids``): the SAME store must NOT
        # synthesise a terminal — the job is still running, so the
        # inspector renders it "running", not "interrupted" (Bug 2).
        path = tmp_path / "s.kohakutr"
        s = SessionStore(str(path))
        try:
            s.init_meta("sess", "agent", "/p", "/w", ["alice"])
            s.append_event(
                "alice", "subagent_call", {"name": "explore", "job_id": "j1"}
            )
            s.flush()
            out = store_mod.session_history_payload(s, "alice", live_job_ids={"j1"})
            terminals = [e for e in out["events"] if e.get("type") == "subagent_result"]
            assert terminals == [], "live job must not get a synthetic terminal"
        finally:
            s.close()


# ── delete_session_files ──────────────────────────────────────


class TestDeleteSessionFiles:
    def test_no_match(self, tmp_path, monkeypatch):
        monkeypatch.setattr(store_mod, "_SESSION_DIR", tmp_path)
        out = store_mod.delete_session_files("ghost")
        assert out == []

    def test_deletes(self, tmp_path, monkeypatch):
        path = _make_session(tmp_path)
        monkeypatch.setattr(store_mod, "_SESSION_DIR", tmp_path)
        live_sessions().add(
            path, session_id="alice", session_dir=str(tmp_path), boot_id="b"
        )
        deleted = store_mod.delete_session_files("alice")
        assert len(deleted) >= 1
        # Path is gone, and so is its live-session row.
        assert not path.exists()
        assert live_sessions().get(path) is None

    @pytest.mark.parametrize("folder", ["", "mirror"])
    @pytest.mark.parametrize("asked", [False, True])
    def test_deletes_the_artifacts_when_asked(
        self, tmp_path, monkeypatch, folder, asked
    ):
        """Also of a session on a worker, whose copy is in ``mirror``."""
        home = tmp_path / folder
        home.mkdir(exist_ok=True)
        _make_session(home)
        artifacts, others = home / "alice.artifacts", home / "alice-2.artifacts"
        for one in (artifacts, others):
            (one / "generated_images").mkdir(parents=True)
            (one / "generated_images" / "a.png").write_bytes(b"png")
        monkeypatch.setattr(store_mod, "_SESSION_DIR", tmp_path)
        assert store_mod.delete_session_files("alice", artifacts=asked)
        assert artifacts.exists() is (not asked)
        assert (others / "generated_images" / "a.png").read_bytes() == b"png"

    def test_deletes_wal_shm_sidecars(self, tmp_path, monkeypatch):
        # Bug #59: SQLite WAL mode writes ``-wal`` + ``-shm`` next to
        # the main file.  Pre-fix ``delete_session_files`` only
        # globbed ``*.kohakutr*``, leaving the sidecars behind to
        # waste disk and confuse re-creates of the same session name.
        path = _make_session(tmp_path)
        wal = path.with_name(path.name + "-wal")
        shm = path.with_name(path.name + "-shm")
        wal.write_bytes(b"fake wal")
        shm.write_bytes(b"fake shm")
        monkeypatch.setattr(store_mod, "_SESSION_DIR", tmp_path)
        store_mod.delete_session_files("alice")
        assert not path.exists()
        assert not wal.exists(), "WAL sidecar leaked after delete"
        assert not shm.exists(), "SHM sidecar leaked after delete"

    def test_deletes_drive_sidecar_family(self, tmp_path, monkeypatch):
        # R1-13: the Drive sidecar family (<name>.kohakutr.drives + its own
        # -wal/-shm) must be deleted too, or sensitive Drive rows survive and a
        # same-name recreate reopens an orphan sidecar.
        path = _make_session(tmp_path)
        drives = path.with_name(path.name + ".drives")
        drives_wal = path.with_name(path.name + ".drives-wal")
        drives_shm = path.with_name(path.name + ".drives-shm")
        for f in (drives, drives_wal, drives_shm):
            f.write_bytes(b"sensitive drive rows")
        monkeypatch.setattr(store_mod, "_SESSION_DIR", tmp_path)
        deleted = store_mod.delete_session_files("alice")
        assert not path.exists()
        assert not drives.exists(), ".drives sidecar leaked after delete"
        assert not drives_wal.exists(), ".drives-wal leaked after delete"
        assert not drives_shm.exists(), ".drives-shm leaked after delete"
        # deletion accounting includes the drive sidecars.
        assert drives in deleted

    def test_locked_drive_sidecar_is_quarantined_and_main_deleted(
        self, tmp_path, monkeypatch
    ):
        # R1-13: a locked .drives sidecar that cannot be unlinked is quarantined
        # (renamed aside) so a same-name recreate cannot reopen it, and the main
        # session is still deleted.
        path = _make_session(tmp_path)
        drives = path.with_name(path.name + ".drives")
        drives.write_bytes(b"sensitive drive rows")
        monkeypatch.setattr(store_mod, "_SESSION_DIR", tmp_path)

        real_unlink = store_mod._unlink_with_retry

        def fake_unlink(p, *a, **kw):
            if ".drives" in p.name:
                raise PermissionError(13, "simulated locked drive sidecar")
            return real_unlink(p, *a, **kw)

        monkeypatch.setattr(store_mod, "_unlink_with_retry", fake_unlink)

        deleted = store_mod.delete_session_files("alice")
        assert not path.exists()  # main session removed
        assert not drives.exists()  # original .drives renamed away
        orphans = list(tmp_path.glob(f"{path.name}.drives.orphan-*"))
        assert len(orphans) == 1  # quarantined so a recreate cannot reopen it
        assert any(".orphan-" in p.name for p in deleted)

    def test_unquarantinable_drive_sidecar_blocks_main_deletion(
        self, tmp_path, monkeypatch
    ):
        # R1-13: a .drives sidecar that can be neither unlinked NOR quarantined
        # (a truly locked handle) must fail the delete BEFORE the main session is
        # removed, so no reopenable orphan survives under a deleted session name.
        path = _make_session(tmp_path)
        drives = path.with_name(path.name + ".drives")
        drives.write_bytes(b"sensitive drive rows")
        monkeypatch.setattr(store_mod, "_SESSION_DIR", tmp_path)

        real_unlink = store_mod._unlink_with_retry

        def fake_unlink(p, *a, **kw):
            if ".drives" in p.name:
                raise PermissionError(13, "simulated locked drive sidecar")
            return real_unlink(p, *a, **kw)

        monkeypatch.setattr(store_mod, "_unlink_with_retry", fake_unlink)

        real_replace = Path.replace

        def fake_replace(self, target):
            if ".drives" in self.name:
                raise PermissionError(13, "cannot rename a locked sidecar")
            return real_replace(self, target)

        monkeypatch.setattr(Path, "replace", fake_replace)

        with pytest.raises(OSError):
            store_mod.delete_session_files("alice")
        # Both the main session and its live .drives survive — consistent pair.
        assert path.exists()
        assert drives.exists()

    def test_same_name_recreate_after_delete_has_no_drives(self, tmp_path):
        # Deleting then recreating a session with the same name must NOT surface
        # stale Drive records from an orphan sidecar (R1-13).
        import asyncio

        from kohakuterrarium.terrarium.drive.models import ActorRef
        from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest
        from kohakuterrarium.terrarium.drive.store.store import (
            open_session_drive_repository,
        )

        worker = ActorRef("creature", "worker")

        async def _run():
            path = tmp_path / "sess.kohakutr"
            store = SessionStore(str(path))
            store.init_meta("sid", "agent", "cfg.yaml", str(tmp_path), ["worker"])
            repo = open_session_drive_repository(store)
            await repo.create_drive(
                CreateDriveRequest(
                    kind="generic",
                    title="secret",
                    scope_type="creature",
                    scope_id="worker",
                    owner=worker,
                    owner_scope="creature",
                    created_by=worker,
                ),
                actor=worker,
                graph_id="g1",
            )
            store.close()

            import kohakuterrarium.studio.persistence.store as smod

            orig = smod._SESSION_DIR
            smod._SESSION_DIR = tmp_path
            try:
                smod.delete_session_files("sess")
            finally:
                smod._SESSION_DIR = orig

            store2 = SessionStore(str(path))
            store2.init_meta("sid2", "agent", "cfg.yaml", str(tmp_path), ["worker"])
            repo2 = open_session_drive_repository(store2)
            from kohakuterrarium.terrarium.drive.requests import DriveQuery

            rows = await repo2.list_drives(DriveQuery())
            store2.close()
            return rows

        rows = asyncio.run(_run())
        assert rows == ()

    def test_busy_migration_prevents_any_session_deletion(self, tmp_path, monkeypatch):
        from kohakuterrarium.terrarium.drive.store import migration
        from kohakuterrarium.utils.file.lock import FileLock

        path = _make_session(tmp_path)
        sidecar = Path(str(path) + ".drives")
        sidecar.write_bytes(b"not yet complete")
        monkeypatch.setattr(store_mod, "_SESSION_DIR", tmp_path)
        monkeypatch.setattr(migration, "_MIGRATE_LOCK_TIMEOUT_S", 0.05)
        monkeypatch.setattr(migration, "_MIGRATE_POLL_S", 0.005)
        monkeypatch.setattr(
            store_mod.drive_migration_lock, "_MIGRATE_LOCK_TIMEOUT_S", 0.05
        )
        monkeypatch.setattr(store_mod.drive_migration_lock, "_MIGRATE_POLL_S", 0.005)
        holder = FileLock(str(sidecar) + ".migrate-lock")
        holder.acquire()
        try:
            with pytest.raises(TimeoutError):
                store_mod.delete_session_files("alice")
            assert path.exists()
            assert sidecar.exists()
        finally:
            holder.release()

    def test_retries_on_transient_permission_error(self, tmp_path, monkeypatch):
        # Bug #59 (Windows-only repro in production): the close-handles
        # nudge happens via Python refcounting which can lag a few ms
        # behind ``unlink``.  ``_unlink_with_retry`` must retry rather
        # than propagate the first ``PermissionError`` straight to the
        # 409 handler.
        path = _make_session(tmp_path)
        monkeypatch.setattr(store_mod, "_SESSION_DIR", tmp_path)
        # Speed up the backoff so the test isn't slow.
        monkeypatch.setattr(store_mod.time, "sleep", lambda _s: None)

        real_unlink = Path.unlink
        calls = {"n": 0}

        def flaky_unlink(self_path, *args, **kw):
            # First call on the main file raises; subsequent succeed.
            if self_path == path and calls["n"] == 0:
                calls["n"] += 1
                raise PermissionError(13, "simulated Windows file lock")
            return real_unlink(self_path, *args, **kw)

        monkeypatch.setattr(Path, "unlink", flaky_unlink)
        deleted = store_mod.delete_session_files("alice")
        assert len(deleted) >= 1
        assert not path.exists()
        assert calls["n"] == 0, "deletion stages names before unlinking detached files"
