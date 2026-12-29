"""Occupancy around recipe session-family quarantine and unlink.

Uses real files. Directory trees, editor swap files, and unknown sidecars
are out of scope and must remain untouched. Production does not call
``try_fast``.
"""

import asyncio
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.session.occupancy.gate import (
    GATE,
    REASON_LEGACY_PENDING,
    ResourceReleaseError,
    try_fast,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.recipe import discard as discard_mod
from kohakuterrarium.terrarium.recipe.discard import (
    _discard_session_family,
    discard_recipe_graph_shielded,
)
from tests.unit.machines.files.file_mutation_enrollment_helpers import (
    assert_idle,
    wait_pending,
)


class _Graph:
    def __init__(self, creature_ids):
        self.creature_ids = creature_ids


class _Topology:
    def __init__(self, graph_id: str):
        self.graphs = {graph_id: _Graph([])}
        self.creature_to_graph = {}


class _OwnedEngine:
    """Weakref-capable engine double for shielded discard occupancy tests."""

    def __init__(self, graph_id: str, store: SessionStore):
        self._topology = _Topology(graph_id)
        self._session_stores = {graph_id: store}
        self._owned_sessions = {graph_id}
        self._creatures = {}
        self._environments = {}
        self._drive_runtime = None
        self._recipe_graph_locks = {}

    async def _drain_drive_topology(self):
        return None


def _session_family(tmp_path, name: str = "recipe.kohakutr") -> Path:
    path = tmp_path / name
    path.write_bytes(b"session")
    path.with_name(path.name + "-wal").write_bytes(b"wal")
    path.with_name(path.name + "-shm").write_bytes(b"shm")
    path.with_name(path.name + ".drives").write_bytes(b"drives")
    path.with_name(path.name + ".drives-wal").write_bytes(b"dwal")
    path.with_name(path.name + ".drives-shm").write_bytes(b"dshm")
    (tmp_path / f"{path.name}.drives.split-intent.json").write_bytes(b"intent")
    (tmp_path / f"{path.name}.drives.split-intent.json.bak").write_bytes(b"bak")
    return path


def _closed_store(path: Path) -> SessionStore:
    store = SessionStore(path)
    store.close(update_status=False)
    return store


class TestDiscardFamilyEnrollment:

    def test_new_occupant_blocks_before_quarantine(self, tmp_path, monkeypatch):
        path = _session_family(tmp_path)
        occupying = try_fast(path, eligible=True)
        assert occupying.lease is not None
        replaces: list[str] = []
        errors: list[BaseException] = []
        done = threading.Event()
        real_replace = Path.replace

        def spy_replace(self, target):
            if Path(self) == path:
                replaces.append(self.name)
                assert GATE.snapshot(path).legacy_active >= 1
                assert GATE.snapshot(path).new_active == 0
            return real_replace(self, target)

        monkeypatch.setattr(Path, "replace", spy_replace)

        def run_discard():
            try:
                _discard_session_family(path)
            except BaseException as exc:
                errors.append(exc)
            finally:
                done.set()

        worker = threading.Thread(target=run_discard)
        worker.start()
        try:
            wait_pending(path, 1)
            assert replaces == []
            assert try_fast(path, eligible=True).reason == REASON_LEGACY_PENDING
            occupying.lease.finish(source_released=True)
            assert done.wait(30) and not errors
            assert not path.exists()
            assert replaces
        finally:
            occupying.lease.finish(source_released=True)
            worker.join(30)
        assert not worker.is_alive() and not errors
        assert_idle(path)

    def test_new_fault_declines_before_quarantine(self, tmp_path, monkeypatch):
        path = _session_family(tmp_path)
        admitted = try_fast(path, eligible=True)
        assert admitted.lease is not None
        admitted.lease.finish(source_released=False)
        replaces: list[object] = []

        def boom_replace(*args, **kwargs):
            replaces.append(args)
            raise AssertionError("must not quarantine after NEW fault")

        monkeypatch.setattr(Path, "replace", boom_replace)
        with pytest.raises(ResourceReleaseError):
            _discard_session_family(path)
        assert path.exists()
        assert replaces == []

    def test_failed_quarantine_rolls_back_and_releases(self, tmp_path, monkeypatch):
        path = _session_family(tmp_path)
        wal = path.with_name(path.name + "-wal")
        occupancy: list[int] = []
        real_replace = Path.replace

        def spy_replace(self, target):
            occupancy.append(GATE.snapshot(path).legacy_active)
            if self == wal:
                raise PermissionError(13, "cannot rename wal")
            return real_replace(self, target)

        monkeypatch.setattr(Path, "replace", spy_replace)
        with pytest.raises(PermissionError):
            _discard_session_family(path)
        assert path.exists()
        assert wal.exists()
        assert occupancy and all(count >= 1 for count in occupancy)
        assert_idle(path)

    def test_unlink_failure_keeps_quarantine_and_releases(self, tmp_path, monkeypatch):
        path = tmp_path / "locked.kohakutr"
        path.write_bytes(b"session")
        real_unlink = Path.unlink

        def fake_unlink(self, *args, **kwargs):
            target = Path(self)
            if ".discard-" in target.name:
                raise PermissionError(13, "simulated locked quarantine")
            return real_unlink(self, *args, **kwargs)

        monkeypatch.setattr(Path, "unlink", fake_unlink)
        _discard_session_family(path)
        assert not path.exists()
        leftovers = list(tmp_path.glob(f"{path.name}.discard-*"))
        assert leftovers
        assert_idle(path)


class TestDiscardShieldedWorker:

    def test_attach_during_admission_wait_rejects_without_deleting(self, tmp_path):
        path = tmp_path / "attach-wait.kohakutr"
        store = _closed_store(path)
        occupying = try_fast(path, eligible=True)
        assert occupying.lease is not None
        graph_id = "g-attach"
        engine = _OwnedEngine(graph_id, store)
        attached = SimpleNamespace(path=path)

        async def run():
            outer = asyncio.create_task(discard_recipe_graph_shielded(engine, graph_id))
            await asyncio.to_thread(wait_pending, path, 1)
            engine._session_stores["new-owner"] = attached
            occupying.lease.finish(source_released=True)
            with pytest.raises(ValueError, match="active session store"):
                await outer
            assert path.exists()
            assert_idle(path)

        try:
            asyncio.run(run())
        finally:
            occupying.lease.finish(source_released=True)

    def test_repeat_cancel_still_finishes_discard_after_admission(self, tmp_path):
        path = tmp_path / "cancel.kohakutr"
        store = _closed_store(path)
        occupying = try_fast(path, eligible=True)
        assert occupying.lease is not None
        graph_id = "g-cancel"
        engine = _OwnedEngine(graph_id, store)

        async def run():
            outer = asyncio.create_task(discard_recipe_graph_shielded(engine, graph_id))
            await asyncio.to_thread(wait_pending, path, 1)
            assert path.exists()
            assert GATE.snapshot(path).legacy_active == 0
            outer.cancel()
            await asyncio.sleep(0)
            outer.cancel()
            await asyncio.sleep(0.05)
            assert not outer.done()
            assert path.exists()
            occupying.lease.finish(source_released=True)
            with pytest.raises(asyncio.CancelledError):
                await outer
            assert not path.exists()
            assert_idle(path)

        try:
            asyncio.run(run())
        finally:
            occupying.lease.finish(source_released=True)

    def test_cleanup_failure_preserves_original_cancellation(
        self, tmp_path, monkeypatch
    ):
        path = tmp_path / "fail-cancel.kohakutr"
        store = _closed_store(path)
        occupying = try_fast(path, eligible=True)
        assert occupying.lease is not None

        def boom_discard(family):
            raise OSError("cleanup boom")

        monkeypatch.setattr(discard_mod, "_discard_members", boom_discard)
        graph_id = "g-fail"
        engine = _OwnedEngine(graph_id, store)

        async def run():
            outer = asyncio.create_task(discard_recipe_graph_shielded(engine, graph_id))
            await asyncio.to_thread(wait_pending, path, 1)
            outer.cancel()
            await asyncio.sleep(0)
            occupying.lease.finish(source_released=True)
            with pytest.raises(asyncio.CancelledError) as caught:
                await outer
            assert isinstance(caught.value.__cause__, OSError)
            assert "cleanup boom" in str(caught.value.__cause__)
            assert path.exists()
            assert_idle(path)

        try:
            asyncio.run(run())
        finally:
            occupying.lease.finish(source_released=True)


async def test_only_the_files_of_the_session_go(tmp_path):
    path = tmp_path / "owned.kohakutr"
    store = _closed_store(path)
    unknown = path.with_name(path.name + ".editor-swp")
    unknown.write_bytes(b"keep")
    await discard_recipe_graph_shielded(_OwnedEngine("g1", store), "g1")
    assert [one.name for one in tmp_path.iterdir()] == [unknown.name]
    assert_idle(path)
