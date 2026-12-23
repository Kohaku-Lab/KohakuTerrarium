"""Unit tests for :mod:`kohakuterrarium.api.routes.runtime_graph`."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes import runtime_graph as rg_mod

# ── helpers / fakes ────────────────────────────────────────────


class _FakeService:
    def __init__(self, snapshot=None):
        self._snapshot = snapshot or {"version": 0, "graphs": []}

    async def runtime_graph_snapshot(self):
        return self._snapshot


# ── /graph route ───────────────────────────────────────────────


class TestRuntimeGraphRoute:
    def test_returns_service_snapshot(self):
        snap = {"version": 1, "graphs": [{"graph_id": "g"}]}
        app = FastAPI()
        app.dependency_overrides[get_service] = lambda: _FakeService(snap)
        app.include_router(rg_mod.router, prefix="/runtime")
        client = TestClient(app)
        resp = client.get("/runtime/graph")
        assert resp.status_code == 200
        assert resp.json() == snap
