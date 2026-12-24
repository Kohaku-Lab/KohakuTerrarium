"""Drives of an old session file move to a file of their own."""

import threading
from contextlib import closing
from pathlib import Path

import pytest

from kohakuterrarium.session.occupancy.gate import GATE, try_fast
from kohakuterrarium.terrarium.drive.store.migration import (
    DRIVE_SCHEMA_VERSION,
    _legacy_same_file_drives,
    _migrate_same_file_drives,
)
from tests.unit.terrarium.drive.store_migration_resource_fixtures import (
    _REAL_CONNECT,
    assert_idle,
    complete_sidecar,
    counts,
    empty_session,
    legacy_db,
    sidecar,
)


class TestMigrateLockOrder:
    def test_complete_sidecar_does_not_wait_on_new(self, tmp_path):
        path = empty_session(tmp_path, "complete.kohakutr")
        dest = complete_sidecar(path)
        occupying = try_fast(path, eligible=True)
        assert occupying.lease is not None
        done = threading.Event()
        errors: list[BaseException] = []

        def run_migrate():
            try:
                _migrate_same_file_drives(path, dest)
            except BaseException as exc:
                errors.append(exc)
            finally:
                done.set()

        worker = threading.Thread(target=run_migrate)
        worker.start()
        try:
            assert done.wait(2)
            assert not errors
            assert GATE.snapshot(path).new_active == 1
        finally:
            occupying.lease.finish(source_released=True)
            worker.join(5)
        assert_idle(path)


class TestRowParity:
    def test_successful_migration_copies_legacy_rows(self, tmp_path):
        path = legacy_db(tmp_path, "parity.kohakutr", drive_count=3, audit_count=2)
        dest = sidecar(path)
        source_drives = counts(path, "drives")
        source_audit = counts(path, "drive_audit")

        _migrate_same_file_drives(path, dest)

        assert counts(path, "drives") == source_drives
        assert counts(path, "drive_audit") == source_audit
        assert counts(dest, "drives") == source_drives
        assert counts(dest, "drive_audit") == source_audit
        conn = _REAL_CONNECT(dest)
        try:
            version = conn.execute(
                "SELECT value FROM drive_meta WHERE key = 'schema_version'"
            ).fetchone()[0]
        finally:
            conn.close()
        assert int(version) == DRIVE_SCHEMA_VERSION
        assert_idle(path)
        assert GATE.snapshot(dest).registered is False

    def test_probe_false_when_no_drive_rows(self, tmp_path):
        path = empty_session(tmp_path, "no-drives.kohakutr")
        assert _legacy_same_file_drives(path) is False
        assert_idle(path)

    def test_rows_that_a_running_session_has_not_folded_in_arrive(self, tmp_path):
        path = legacy_db(tmp_path, "running.kohakutr")
        with closing(_REAL_CONNECT(path)) as running:
            running.execute("PRAGMA journal_mode = WAL")
            running.execute("INSERT INTO drives VALUES ('late', '{}')")
            running.commit()
            _migrate_same_file_drives(path, sidecar(path))
        assert ("late", "{}") in counts(sidecar(path), "drives")

    def test_a_session_file_that_cannot_be_read_gets_no_drives(self, tmp_path):
        path = tmp_path / "damaged.kohakutr"
        path.write_bytes(b"SQLite format 3\x00" + b"\xff" * 80)
        _migrate_same_file_drives(str(path), sidecar(str(path)))
        assert [file.name for file in tmp_path.glob("*.drives")] == []

    def test_a_failed_last_step_leaves_nothing_behind(self, tmp_path, monkeypatch):
        path = legacy_db(tmp_path, "publish.kohakutr")

        def fail(self, target):
            raise OSError("publication failed")

        monkeypatch.setattr(Path, "replace", fail)
        with pytest.raises(OSError, match="publication failed"):
            _migrate_same_file_drives(path, sidecar(path))
        assert not list(tmp_path.glob("*.migrating.*"))
        assert_idle(path)
