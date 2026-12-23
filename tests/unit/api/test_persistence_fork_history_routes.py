"""Unit tests for the persistence fork + history routes."""

import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from kohakuterrarium.api import session_folders as folders_mod
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence import fork as fork_mod
from kohakuterrarium.api.routes.persistence import history as history_mod
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.sessions import reading
from kohakuterrarium.studio.persistence import fork as fork_handler_mod
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.node_link import node_under_test


def _app(router) -> FastAPI:
    app = FastAPI()
    app.include_router(router, prefix="/api")
    return app


def _live(store) -> LocalTerrariumService:
    """An engine whose graph ``graph_live1`` writes to ``store``."""
    engine = Terrarium()
    engine._session_stores = {"graph_live1": store}
    return LocalTerrariumService(engine)


def _store(path) -> SessionStore:
    store = SessionStore(str(path))
    store.init_meta("alice", "agent", "/p", "/w", ["alice"])
    store.checkpoint()
    return store


# ── fork ────────────────────────────────────────────────────────


class TestForkRoute:
    def test_session_missing(self, monkeypatch):
        monkeypatch.setattr(
            folders_mod, "resolve_session_path", lambda n, *_a, **_k: None
        )
        client = TestClient(_app(fork_mod.router))
        resp = client.post(
            "/api/ghost/fork",
            json={"at_event_id": 5},
        )
        assert resp.status_code == 404

    def test_success(self, monkeypatch):
        monkeypatch.setattr(
            folders_mod,
            "resolve_session_path",
            lambda n, *_a, **_k: Path("/x/s.kohakutr"),
        )

        async def fake_fork(path, **kwargs):
            return {
                "session_id": "s-fork-1",
                "fork_point": kwargs["at_event_id"],
                "path": "/x/s-fork-1.kohakutr.v2",
            }

        monkeypatch.setattr(fork_mod, "fork_session_handler", fake_fork)
        client = TestClient(_app(fork_mod.router))
        resp = client.post(
            "/api/sess/fork",
            json={"at_event_id": 5, "name": "branch-x"},
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["session_id"] == "s-fork-1"
        assert body["fork_point"] == 5

    def test_live_fork_reuses_the_attached_store(self, monkeypatch, tmp_path):
        # Forking a LIVE session (by graph_id or file stem) must go
        # through the engine's open store — a second open of the
        # actively-written source IOERRs on POSIX. Both source-open
        # entry points are bombed; the REAL fork runs.
        store_path = tmp_path / "alice_3f2a9c11.kohakutr"
        store = SessionStore(str(store_path))
        store.init_meta("alice", "agent", "/p", "/w", ["alice"])
        store.append_event("alice", "user_message", {"content": "hi"})
        store.checkpoint()

        def _bomb(*a, **k):
            raise AssertionError("live fork must not open the source session file")

        monkeypatch.setattr(folders_mod, "resolve_session_path", _bomb)
        monkeypatch.setattr(fork_handler_mod, "SessionStore", _bomb)

        app = _app(fork_mod.router)
        app.dependency_overrides[get_service] = lambda: _live(store)
        client = TestClient(app)
        try:
            resp = client.post(
                "/api/alice_3f2a9c11/fork",
                json={"at_event_id": 1, "name": "pin-fork"},
            )
            assert resp.status_code == 201, resp.text
            assert resp.json()["fork_point"] == 1
            # The child landed on disk as a REAL fork of the live source.
            assert Path(resp.json()["path"]).exists()
        finally:
            store.close()

    async def test_live_fork_does_not_block_event_loop(self, monkeypatch, tmp_path):
        loop_thread = threading.get_ident()
        worker_threads = []
        store_path = tmp_path / "alice_slow_fork.kohakutr"
        store = SessionStore(str(store_path))
        store.init_meta("alice", "agent", "/p", "/w", ["alice"])
        store.append_event("alice", "user_message", {"content": "hi"})
        store.checkpoint()

        real_find = fork_handler_mod.find_fork_point

        def record_find(*a, **k):
            worker_threads.append(threading.get_ident())
            return real_find(*a, **k)

        def _bomb(*a, **k):
            raise AssertionError("live fork must not open the source session file")

        monkeypatch.setattr(folders_mod, "resolve_session_path", _bomb)
        monkeypatch.setattr(fork_handler_mod, "SessionStore", _bomb)
        monkeypatch.setattr(fork_handler_mod, "find_fork_point", record_find)

        app = _app(fork_mod.router)
        app.dependency_overrides[get_service] = lambda: _live(store)
        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(
                transport=transport, base_url="http://test"
            ) as client:
                resp = await client.post(
                    "/api/alice_slow_fork/fork",
                    json={"at_event_id": 1, "name": "slow-fork"},
                )
            assert resp.status_code == 201, resp.text
            assert worker_threads
            assert loop_thread not in worker_threads
        finally:
            store.close()


# ── history ─────────────────────────────────────────────────────


class TestHistoryRoutes:
    def test_unpaged_saved_history_is_rejected_without_full_scan(self, monkeypatch):
        scanned = []

        def fake_payload(*_a, **_k):
            scanned.append("payload")
            return {"events": ["x"] * 10_000}

        monkeypatch.setattr(
            folders_mod,
            "resolve_session_path",
            lambda _n: Path("/x/s.kohakutr"),
        )
        monkeypatch.setattr(history_mod, "_saved_history_page", fake_payload)
        client = TestClient(_app(history_mod.router))
        resp = client.get("/api/sess/history/alice", params={"paged": False})
        assert resp.status_code == 400
        assert "paged" in resp.json()["detail"]
        assert scanned == []

    def test_unpaged_live_history_is_rejected_without_full_scan(self, monkeypatch):
        scanned = []

        def fake_from_store(*_a, **_k):
            scanned.append("from_store")
            return {"events": ["x"] * 10_000}

        store = SimpleNamespace(_path="/x/live.kohakutr")
        monkeypatch.setattr(reading, "history_page_from_store", fake_from_store)
        app = _app(history_mod.router)
        app.dependency_overrides[get_service] = lambda: _live(store)
        resp = TestClient(app).get(
            "/api/graph_live1/history/root", params={"paged": False}
        )
        assert resp.status_code == 400
        assert "paged" in resp.json()["detail"]
        assert scanned == []

    def test_zero_limit_is_rejected_as_unbounded(self, monkeypatch):
        monkeypatch.setattr(
            folders_mod,
            "resolve_session_path",
            lambda _n: Path("/x/s.kohakutr"),
        )
        monkeypatch.setattr(
            history_mod,
            "_saved_history_page",
            lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("full scan")),
        )
        client = TestClient(_app(history_mod.router))
        resp = client.get("/api/sess/history/alice", params={"limit": 0})
        assert resp.status_code == 400
        detail = resp.json()["detail"]
        assert "paged" in detail or "limit" in detail

    async def test_unpaged_reject_does_not_block_event_loop(self, monkeypatch):
        scanned = []

        def full_scan(*_a, **_k):
            scanned.append("page")
            return {"events": []}

        store = SimpleNamespace(_path="/x/live.kohakutr")
        monkeypatch.setattr(reading, "history_page_from_store", full_scan)
        app = _app(history_mod.router)
        app.dependency_overrides[get_service] = lambda: _live(store)
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get(
                "/api/graph_live1/history/root", params={"paged": "false"}
            )
        assert resp.status_code == 400
        assert scanned == []

    async def test_live_history_page_does_not_block_event_loop(
        self, monkeypatch, tmp_path
    ):
        loop_thread = threading.get_ident()
        worker_threads = []

        def record_page(*_a, **_k):
            worker_threads.append(threading.get_ident())
            return {"target": "alice", "events": []}

        store_path = tmp_path / "live-page.kohakutr"
        store = SessionStore(str(store_path))
        store.init_meta("alice", "agent", "/p", "/w", ["alice"])
        store.checkpoint()
        monkeypatch.setattr(reading, "history_page_from_store", record_page)
        app = _app(history_mod.router)
        app.dependency_overrides[get_service] = lambda: _live(store)
        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(
                transport=transport, base_url="http://test"
            ) as client:
                resp = await client.get("/api/graph_live1/history/alice")
            assert resp.status_code == 200, resp.text
            assert worker_threads
            assert loop_thread not in worker_threads
        finally:
            store.close()

    async def test_live_history_detail_does_not_block_event_loop(
        self, monkeypatch, tmp_path
    ):
        loop_thread = threading.get_ident()
        worker_threads = []

        def record_detail(*_a, **_k):
            worker_threads.append(threading.get_ident())
            return {"target": "alice", "value": None}

        store_path = tmp_path / "live-detail.kohakutr"
        store = SessionStore(str(store_path))
        store.init_meta("alice", "agent", "/p", "/w", ["alice"])
        store.checkpoint()
        monkeypatch.setattr(reading, "history_detail", record_detail)
        app = _app(history_mod.router)
        app.dependency_overrides[get_service] = lambda: _live(store)
        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(
                transport=transport, base_url="http://test"
            ) as client:
                resp = await client.get(
                    "/api/graph_live1/history/alice/detail",
                    params={"stream": "events", "ref": "r", "history_id": "h1"},
                )
            assert resp.status_code == 200, resp.text
            assert worker_threads
            assert loop_thread not in worker_threads
        finally:
            store.close()

    async def test_live_history_index_does_not_block_event_loop(
        self, monkeypatch, tmp_path
    ):
        loop_thread = threading.get_ident()
        worker_threads = []

        def record_index(*_a, **_k):
            worker_threads.append(threading.get_ident())
            return {"session_name": "live", "targets": []}

        store_path = tmp_path / "live-index.kohakutr"
        store = SessionStore(str(store_path))
        store.init_meta("alice", "agent", "/p", "/w", ["alice"])
        store.checkpoint()
        monkeypatch.setattr(reading, "history_index_from_store", record_index)
        app = _app(history_mod.router)
        app.dependency_overrides[get_service] = lambda: _live(store)
        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(
                transport=transport, base_url="http://test"
            ) as client:
                resp = await client.get("/api/graph_live1/history")
            assert resp.status_code == 200, resp.text
            assert worker_threads
            assert loop_thread not in worker_threads
        finally:
            store.close()

    def test_saved_paging_invalid_limit_returns_400(self, monkeypatch, tmp_path):
        path = tmp_path / "paged-validation.kohakutr"
        store = SessionStore(path)
        store.append_event("alice", "user_input", {"content": "hello"})
        store.close(update_status=False)
        monkeypatch.setattr(
            folders_mod, "resolve_session_path", lambda _, *_a, **_k: path
        )
        client = TestClient(_app(history_mod.router))
        response = client.get(
            "/api/paged-validation/history/alice",
            params={"paged": "true", "limit": 0},
        )
        assert response.status_code == 400
        assert "limit" in response.json()["detail"]

    def test_index_missing(self, monkeypatch):
        monkeypatch.setattr(
            folders_mod, "resolve_session_path", lambda n, *_a, **_k: None
        )
        client = TestClient(_app(history_mod.router))
        resp = client.get("/api/ghost/history")
        assert resp.status_code == 404

    def test_index_success(self, monkeypatch):
        monkeypatch.setattr(
            folders_mod,
            "resolve_session_path",
            lambda n, *_a, **_k: Path("/x/s.kohakutr"),
        )
        monkeypatch.setattr(
            history_mod,
            "history_index_payload",
            lambda p: {"session_name": "s", "targets": ["a", "b"]},
        )
        client = TestClient(_app(history_mod.router))
        resp = client.get("/api/sess/history")
        assert resp.status_code == 200
        assert resp.json()["targets"] == ["a", "b"]

    def test_target_missing(self, monkeypatch):
        monkeypatch.setattr(
            folders_mod, "resolve_session_path", lambda n, *_a, **_k: None
        )
        client = TestClient(_app(history_mod.router))
        resp = client.get("/api/ghost/history/alice")
        assert resp.status_code == 404

    def test_target_success(self, monkeypatch):
        monkeypatch.setattr(
            folders_mod,
            "resolve_session_path",
            lambda n, *_a, **_k: Path("/x/s.kohakutr"),
        )

        def fake_page(path, target, **_k):
            return {"target": target, "events": []}

        monkeypatch.setattr(history_mod, "_saved_history_page", fake_page)
        client = TestClient(_app(history_mod.router))
        resp = client.get("/api/sess/history/alice")
        assert resp.status_code == 200
        assert resp.json()["target"] == "alice"

    def test_target_unquoted(self, monkeypatch):
        monkeypatch.setattr(
            folders_mod,
            "resolve_session_path",
            lambda n, *_a, **_k: Path("/x/s.kohakutr"),
        )

        def fake_page(path, target, **_k):
            return {"target": target, "events": []}

        monkeypatch.setattr(history_mod, "_saved_history_page", fake_page)
        client = TestClient(_app(history_mod.router))
        # URL-encoded "a:b" → "a%3Ab"
        resp = client.get("/api/sess/history/a%3Ab")
        assert resp.status_code == 200
        assert resp.json()["target"] == "a:b"

    def test_saved_target_page_does_not_thread_live_job_ids(self, monkeypatch):
        monkeypatch.setattr(
            folders_mod,
            "resolve_session_path",
            lambda n, *_a, **_k: Path("/x/s.kohakutr"),
        )
        captured = {}

        def fake_page(path, target, **kwargs):
            captured["kwargs"] = kwargs
            return {"target": target, "events": []}

        monkeypatch.setattr(history_mod, "_saved_history_page", fake_page)
        client = TestClient(_app(history_mod.router))
        resp = client.get("/api/sess/history/root")
        assert resp.status_code == 200
        assert "live_job_ids" not in captured["kwargs"]

    @pytest.mark.parametrize("way", ("local", "linked"))
    async def test_a_page_of_a_running_session_knows_its_running_jobs(
        self, monkeypatch, tmp_path, way
    ):
        """A sub-agent still at work is not shown as interrupted."""
        engine = await TestTerrariumBuilder().with_creature("root").build()
        root = engine.get_creature("root")
        root.agent._direct_job_meta = {"job_abc": {}}
        store = _store(tmp_path / "live.kohakutr")
        engine._session_stores = {root.graph_id: store}
        captured = {}

        def fake_page(store, **kwargs):
            captured.update(kwargs, path=store.path)
            return {"target": kwargs["target"], "events": []}

        monkeypatch.setattr(reading, "history_page_from_store", fake_page)
        async with node_under_test(engine, way) as node:
            page = await node.service.node_call(
                "sessions.history_page",
                {"name": root.graph_id, "target": "root", "limit": 5},
            )
        assert page == {"target": "root", "events": []}
        assert captured["live_job_ids"] == {"job_abc"}
        assert captured["path"] == store.path
        assert (captured["session_name"], captured["limit"]) == ("live", 5)

    def test_live_history_never_reopens_the_store_file(self, monkeypatch, tmp_path):
        # THE CI bug (POSIX): a second SessionStore open of the live,
        # actively-written file fails with SQLITE_IOERR. While the
        # session is live, history — addressed by graph_id OR by the
        # store's file stem — must reuse the engine's open store, so
        # every disk-open entry point is bombed.
        store_path = tmp_path / "alice_3f2a9c11.kohakutr"
        store = SessionStore(str(store_path))
        store.init_meta("alice", "agent", "/p", "/w", ["alice"])
        store.checkpoint()

        def _bomb(*a, **k):
            raise AssertionError("live history must not open the session file")

        monkeypatch.setattr(folders_mod, "resolve_session_path", _bomb)
        monkeypatch.setattr(history_mod, "history_index_payload", _bomb, raising=False)
        monkeypatch.setattr(history_mod, "_saved_history_page", _bomb)

        app = _app(history_mod.router)
        app.dependency_overrides[get_service] = lambda: _live(store)
        client = TestClient(app)
        try:
            for name in ("graph_live1", "alice_3f2a9c11"):
                index = client.get(f"/api/{name}/history")
                assert index.status_code == 200, (name, index.text)
                assert index.json()["session_name"] == "alice_3f2a9c11"
                target = client.get(f"/api/{name}/history/alice")
                assert target.status_code == 200, (name, target.text)
        finally:
            store.close()
