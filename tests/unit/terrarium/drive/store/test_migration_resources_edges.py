"""Unfinished, damaged and contended Drive sidecars when old Drives are taken over."""

import threading
import time
from pathlib import Path

import pytest

import kohakuterrarium.terrarium.drive.store.migration as migration
from kohakuterrarium.session.occupancy.gate import GATE
from kohakuterrarium.utils.file.lock import FileLock
from tests.unit.terrarium.drive.store_migration_resource_fixtures import (
    _REAL_CONNECT,
    assert_idle,
    complete_sidecar,
    empty_session,
    legacy_db,
    sidecar,
)


def _meta_file(path: str, value: str | None = None, *, table: bool = True) -> str:
    conn = _REAL_CONNECT(path)
    if table:
        conn.execute("CREATE TABLE drive_meta (key TEXT PRIMARY KEY, value TEXT)")
        if value is not None:
            conn.execute(
                "INSERT INTO drive_meta(key, value) VALUES('schema_version', ?)",
                (value,),
            )
    else:
        conn.execute("CREATE TABLE other (x INTEGER)")
    conn.commit()
    conn.close()
    return path


def _without_marker(path):
    _meta_file(path, table=False)


def _without_version(path):
    _meta_file(path)


def _version_zero(path):
    _meta_file(path, "0")


def _damaged(path):
    Path(path).write_bytes(b"SQLite format 3\x00" + b"\xff" * 80)


@pytest.mark.parametrize(
    "make", [_without_marker, _without_version, _version_zero, _damaged]
)
def test_a_half_made_or_damaged_sidecar_is_not_complete(tmp_path, make):
    dest = str(tmp_path / "s.drives")
    make(dest)
    assert migration._sidecar_is_complete(dest) is False


def test_a_probe_without_time_left_says_not_complete(tmp_path):
    dest = complete_sidecar(empty_session(tmp_path, "budget.kohakutr"))
    assert migration._sidecar_is_complete(dest, timeout_s=5.0) is True
    assert migration._sidecar_is_complete(dest, timeout_s=0) is False


class TestQuarantineAndSweep:

    def test_wal_only_is_quarantined(self, tmp_path):
        dest = str(tmp_path / "wal-only.drives")
        Path(dest + "-wal").write_bytes(b"wal")
        migration._quarantine_incomplete_sidecar(dest)
        assert not Path(dest + "-wal").exists()
        assert Path(dest + ".corrupt-wal").exists()

    def test_replace_oserror_unlinks_source(self, tmp_path, monkeypatch):
        dest = str(tmp_path / "replace.drives")
        Path(dest).write_bytes(b"incomplete")

        def boom_replace(self, target):
            raise OSError("replace blocked")

        monkeypatch.setattr(Path, "replace", boom_replace)
        migration._quarantine_incomplete_sidecar(dest)
        assert not Path(dest).exists()

    def test_sweep_skips_non_attempt_names(self, tmp_path):
        dest = str(tmp_path / "s.drives")
        prefix = Path(dest).name + ".migrating."
        keep_short = tmp_path / (prefix + "nope")
        keep_extra = tmp_path / (prefix + ("a" * 32) + "-extra")
        keep_upper = tmp_path / (prefix + ("B" * 32))
        family = ("", "-journal", "-wal", "-shm")
        drop = [tmp_path / (prefix + ("c" * 32) + end) for end in family]
        for item in (keep_short, keep_extra, keep_upper, *drop):
            item.write_bytes(b"tmp")
        migration._sweep_abandoned_migration_temps(dest)
        assert keep_short.exists()
        assert keep_extra.exists()
        assert keep_upper.exists()
        assert not any(item.exists() for item in drop)


class TestMigrateEarlyReturns:
    def test_waiter_returns_when_peer_completes_without_lock(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(migration, "_MIGRATE_POLL_S", 0.01)
        path = empty_session(tmp_path, "peer.kohakutr")
        dest = sidecar(path)
        holder = FileLock(dest + ".migrate-lock")
        holder.acquire()
        # Nobody waits longer than the time there is.
        with monkeypatch.context() as short:
            short.setattr(migration, "_MIGRATE_LOCK_TIMEOUT_S", 0.0)
            with pytest.raises(TimeoutError):
                migration._migrate_same_file_drives(path, dest)
        done = threading.Event()
        errors: list[BaseException] = []

        def run():
            try:
                migration._migrate_same_file_drives(path, dest)
            except BaseException as exc:
                errors.append(exc)
            finally:
                done.set()

        worker = threading.Thread(target=run)
        worker.start()
        try:
            deadline = time.monotonic() + 2.0
            while (
                time.monotonic() < deadline and GATE.snapshot(path).legacy_active == 0
            ):
                time.sleep(0.01)
            complete_sidecar(path)
            assert done.wait(30)
            assert errors == []
            assert migration._sidecar_is_complete(dest) is True
        finally:
            holder.release()
            worker.join(30)
        assert_idle(path)

    def test_incomplete_destination_is_quarantined_then_rebuilt(
        self, tmp_path, monkeypatch
    ):
        path = legacy_db(tmp_path, "rebuild-incomplete.kohakutr")
        dest = sidecar(path)

        def no_room(self, target):
            raise OSError(28, f"no room for {target}")

        # One that breaks off leaves nothing of its own behind.
        with monkeypatch.context() as broken:
            broken.setattr(Path, "replace", no_room)
            with pytest.raises(OSError, match="no room"):
                migration._migrate_same_file_drives(path, dest)
        assert not Path(dest).exists() and not list(tmp_path.glob("*.migrating.*"))
        Path(dest).write_bytes(b"incomplete-bytes")
        migration._migrate_same_file_drives(path, dest)
        assert Path(dest + ".corrupt").exists()
        assert migration._sidecar_is_complete(dest) is True
        assert_idle(path)

    def test_incomplete_destination_without_legacy_rows_is_quarantined(self, tmp_path):
        path = empty_session(tmp_path, "no-legacy.kohakutr")
        dest = sidecar(path)
        Path(dest).write_bytes(b"incomplete-bytes")
        migration._migrate_same_file_drives(path, dest)
        assert Path(dest + ".corrupt").exists()
        assert not Path(dest).exists()
        assert_idle(path)
