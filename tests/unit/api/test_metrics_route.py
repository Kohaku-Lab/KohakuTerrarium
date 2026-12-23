"""Unit tests for :mod:`kohakuterrarium.api.routes.metrics`."""

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium import tool
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes import metrics as metrics_mod
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.studio.sessions.handles import Session, SessionListing
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.node_link import node_under_test


class _FakeAggregator:
    def __init__(self, snap=None):
        self._snap = snap or {"counters": {"a": 1}}

    def snapshot(self):
        return dict(self._snap)


def _service():
    return LocalTerrariumService(Terrarium())


def _session_lifecycle(monkeypatch, sessions=None, session_map=None):
    lifecycle = SimpleNamespace(
        list_sessions=lambda svc: list(sessions or []),
        get_session=lambda svc, sid: (session_map or {}).get(sid)
        or Session(session_id=sid, name=sid),
    )
    monkeypatch.setattr(metrics_mod, "_session_lifecycle", lambda: lifecycle)
    return lifecycle


def _client(service, monkeypatch, *, aggregator=None, sessions=None, session_map=None):
    monkeypatch.setattr(
        metrics_mod, "get_aggregator", lambda: aggregator or _FakeAggregator()
    )
    _session_lifecycle(monkeypatch, sessions, session_map)
    app = FastAPI()
    app.dependency_overrides[get_service] = lambda: service
    app.include_router(metrics_mod.router, prefix="/metrics")
    return TestClient(app)


# ── /snapshot ──────────────────────────────────────────────────


class TestMetricsSnapshot:
    def test_basic_no_sessions(self, monkeypatch):
        service = _service()
        client = _client(service, monkeypatch)
        resp = client.get("/metrics/snapshot")
        assert resp.status_code == 200
        body = resp.json()
        assert body["counters"] == {"a": 1}
        gauges = body["gauges"]
        assert gauges["sessions_open"] == 0
        assert gauges["agents_running"] == 0

    def test_solo_and_multi_classification(self, monkeypatch):
        service = _service()
        sessions = [
            SessionListing(session_id="g1", name="x", creatures=1),
            SessionListing(session_id="g2", name="y", creatures=3),
        ]
        session_map = {
            "g1": Session(
                session_id="g1",
                name="x",
                creatures=[{"creature_id": "c1"}],
            ),
            "g2": Session(
                session_id="g2",
                name="y",
                creatures=[
                    {"creature_id": "c2"},
                    {"creature_id": "c3"},
                    {"creature_id": "c4"},
                ],
            ),
        }
        client = _client(
            service, monkeypatch, sessions=sessions, session_map=session_map
        )
        resp = client.get("/metrics/snapshot")
        gauges = resp.json()["gauges"]
        assert gauges["creatures_running"] == 1  # solo
        assert gauges["terrariums_running"] == 1  # multi
        assert gauges["sessions_open"] == 2
        assert gauges["agents_running"] == 4  # 1 + 3

    @pytest.mark.parametrize("way", ("local", "cluster"))
    async def test_mcp_servers_connected(self, monkeypatch, way):
        engine = await (
            TestTerrariumBuilder().with_creature("alice").with_creature("bob").build()
        )
        engine.get_creature("alice").agent._mcp_manager = SimpleNamespace(
            _sessions={"server-a": object(), "server-b": object()}
        )
        _client(None, monkeypatch)
        async with node_under_test(engine, way) as node:
            gauges = (await metrics_mod.read_metrics(node.service))["gauges"]
        assert gauges["mcp_servers_connected"] == 2

    @pytest.mark.parametrize("way", ("local", "cluster"))
    async def test_running_tools_are_counted(self, monkeypatch, tmp_path, way):
        begun, end = asyncio.Event(), asyncio.Event()

        @tool
        async def wait() -> str:
            """Wait for the test."""
            begun.set()
            await end.wait()
            return "done"

        _client(None, monkeypatch)
        async with Terrarium() as engine:
            alice = await engine.add_creature(
                AgentConfig(name="alice", tool_format="bracket"),
                llm=ScriptedLLM(["[/wait][wait/]", "ready"]),
                tools=[wait],
                pwd=str(tmp_path),
            )
            async with node_under_test(engine, way) as node:

                async def count() -> int:
                    return (await metrics_mod.read_metrics(node.service))["gauges"][
                        "jobs_running"
                    ]

                assert await count() == 0
                turn = asyncio.create_task(alice.run("wait"))
                await asyncio.wait_for(begun.wait(), 5)
                assert await count() == 1
                end.set()
                await turn
                assert await count() == 0

    def test_get_session_failure_swallowed(self, monkeypatch):
        service = _service()
        # ``get_session`` raises — the gauge computation tolerates it.
        lifecycle = _session_lifecycle(
            monkeypatch,
            [SessionListing(session_id="g1", name="x", creatures=1)],
        )

        def boom(svc, sid):
            raise RuntimeError("dead")

        lifecycle.get_session = boom
        monkeypatch.setattr(metrics_mod, "get_aggregator", lambda: _FakeAggregator())
        app = FastAPI()
        app.dependency_overrides[get_service] = lambda: service
        app.include_router(metrics_mod.router, prefix="/metrics")
        client = TestClient(app)
        resp = client.get("/metrics/snapshot")
        assert resp.status_code == 200
        gauges = resp.json()["gauges"]
        # The listing-derived gauges still count the session; only the
        # get_session-dependent gauges (agents_running, mcp) zero out
        # because that lookup raised and is swallowed per-session.
        assert gauges["sessions_open"] == 1
        assert gauges["creatures_running"] == 1
        assert gauges["agents_running"] == 0
        assert gauges["mcp_servers_connected"] == 0
