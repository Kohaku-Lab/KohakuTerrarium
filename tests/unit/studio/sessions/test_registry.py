"""Unit tests for :mod:`kohakuterrarium.studio.sessions.registry`.

The headline pin is ISOLATION: two services / engines in one process
must not share session bookkeeping (the audit-verified defect was a
module-global ``_meta`` dict that cross-contaminated every Studio /
LocalTerrariumService instance).
"""

from types import SimpleNamespace

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions.registry import (
    get_session_meta,
    get_session_store,
    list_session_stores,
    meta_for,
    registry_for,
    release_stale_store,
    stores_for,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.file.lock import FileLock


class TestRegistryIsolation:
    async def test_two_services_two_engines_do_not_cross_contaminate(self):
        """The audit defect: two engines sharing one module-global dict."""
        t1, t2 = Terrarium(), Terrarium()
        svc1, svc2 = LocalTerrariumService(t1), LocalTerrariumService(t2)
        try:
            meta_for(svc1)["sid-a"] = {"name": "alpha"}
            # The second service must NOT see the first one's session.
            assert "sid-a" not in meta_for(svc2)
            assert get_session_meta(svc2, "sid-a") == {}
            # ... and writes on the second don't leak back.
            meta_for(svc2)["sid-b"] = {"name": "bravo"}
            assert "sid-b" not in meta_for(svc1)
            # Stores are isolated the same way.
            stores_for(svc1)["sid-a"] = SimpleNamespace(name="store-a")
            assert get_session_store(svc2, "sid-a") is None
            assert list_session_stores(svc2) == []
        finally:
            await t1.shutdown()
            await t2.shutdown()

    async def test_service_and_raw_engine_share_one_registry(self):
        """Anchor is the ENGINE: a LocalTerrariumService wrapper created
        per-request (the L4 pool does this) must see the same registry
        as the raw engine and as any other wrapper of that engine."""
        t = Terrarium()
        wrapper1, wrapper2 = LocalTerrariumService(t), LocalTerrariumService(t)
        try:
            meta_for(wrapper1)["sid"] = {"name": "shared"}
            assert meta_for(t)["sid"] == {"name": "shared"}
            assert meta_for(wrapper2)["sid"] == {"name": "shared"}
            assert registry_for(t) is registry_for(wrapper1)
        finally:
            await t.shutdown()

    def test_multi_node_like_service_anchors_on_itself(self):
        """A lab-host service (exposes ``connected_nodes``) has no host
        engine — its remote-session cache anchors on the service."""
        svc = SimpleNamespace(connected_nodes=lambda: [])
        meta_for(svc)["sid-r"] = {"on_node": "worker-1"}
        assert get_session_meta(svc, "sid-r") == {"on_node": "worker-1"}
        # A second lab-host service is independent.
        other = SimpleNamespace(connected_nodes=lambda: [])
        assert meta_for(other) == {}


class TestReleaseStaleStore:
    async def test_closes_the_store_holding_the_lease(self, tmp_path):
        t = Terrarium()
        try:
            session_path = tmp_path / "s.kohakutr"
            stores_for(t)["sid"] = SessionStore(str(session_path), writer_lock=True)

            release_stale_store(t, session_path)

            assert "sid" not in stores_for(t)
            # The writer lock is free again, so a delete can proceed.
            lock = FileLock(str(session_path) + ".lock")
            lock.acquire()
            lock.release()
        finally:
            await t.shutdown()

    async def test_leaves_stores_for_other_files_alone(self, tmp_path):
        t = Terrarium()
        try:
            store = SessionStore(str(tmp_path / "b.kohakutr"), writer_lock=True)
            try:
                stores_for(t)["other"] = store
                release_stale_store(t, tmp_path / "a.kohakutr")
                assert stores_for(t)["other"] is store
            finally:
                store.close(update_status=False)
        finally:
            await t.shutdown()
