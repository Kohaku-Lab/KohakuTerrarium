"""The files of saved sessions: where they are, what they take, what goes with them."""

from pathlib import Path

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence import delete_family
from kohakuterrarium.studio.persistence import store as store_mod
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest, DriveQuery
from kohakuterrarium.terrarium.drive.store import migration
from kohakuterrarium.terrarium.drive.store.store import open_session_drive_repository
from kohakuterrarium.utils.file.lock import FileLock
from kohakuterrarium.utils.config_dir import config_dir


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


class TestDiskUsage:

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

    @pytest.mark.parametrize("running", [False, True])
    def test_a_job_without_an_end_was_interrupted_unless_it_runs(
        self, tmp_path, running
    ):
        store = SessionStore(str(tmp_path / "s.kohakutr"))
        try:
            store.init_meta("sess", "agent", "/p", "/w", ["alice"])
            job = {"name": "explore", "job_id": "j1"}
            store.append_event("alice", "subagent_call", job)
            store.flush()
            live = {"live_job_ids": {"j1"}} if running else {}
            out = store_mod.session_history_payload(store, "alice", **live)
        finally:
            store.close()
        ends = [e["job_id"] for e in out["events"] if e["type"] == "subagent_result"]
        assert ends == ([] if running else ["j1"])


class TestDeleteSessionFiles:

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

        monkeypatch.setattr(delete_family, "_RENAME_PAUSE_S", 0)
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

    async def test_a_new_session_of_the_same_name_has_no_old_drives(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(store_mod, "_SESSION_DIR", tmp_path)
        worker = ActorRef("creature", "worker")
        path = tmp_path / "sess.kohakutr"
        store = SessionStore(str(path))
        store.init_meta("sid", "agent", "cfg.yaml", str(tmp_path), ["worker"])
        asked = CreateDriveRequest(
            kind="generic",
            title="secret",
            scope_type="creature",
            scope_id="worker",
            owner=worker,
            owner_scope="creature",
            created_by=worker,
        )
        repository = open_session_drive_repository(store)
        await repository.create_drive(asked, actor=worker, graph_id="g1")
        store.close()
        # What a process that was killed leaves beside its files.
        endings = [
            f"{part}{side}" for part in ("", ".drives") for side in ("-wal", "-shm")
        ]
        beside = [path.with_name(path.name + ending) for ending in endings]
        for file in beside:
            file.write_bytes(b"left")
        store_mod.delete_session_files("sess")
        assert not any(file.exists() for file in [path, *beside])

        store = SessionStore(str(path))
        try:
            store.init_meta("sid2", "agent", "cfg.yaml", str(tmp_path), ["worker"])
            repository = open_session_drive_repository(store)
            assert await repository.list_drives(DriveQuery()) == ()
        finally:
            store.close()

    def test_busy_migration_prevents_any_session_deletion(self, tmp_path, monkeypatch):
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
