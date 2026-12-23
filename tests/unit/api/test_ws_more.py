"""Coverage push for api/ws/{logs,runtime_graph}.

Mostly exercises endpoint dispatch via TestClient: connects, drives
one round-trip, disconnects to break the long-running pump loops.
"""

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_engine, get_service
from kohakuterrarium.api.ws import (
    logs as ws_logs,
    runtime_graph as ws_rg,
)
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


def _app(routers, *, engine=None, service=None):
    app = FastAPI()
    app.dependency_overrides[get_engine] = lambda: engine or SimpleNamespace()
    app.dependency_overrides[get_service] = lambda: service or SimpleNamespace()
    for r in routers:
        app.include_router(r)
    return app


# ── ws/logs error paths ─────────────────────────────────────


class TestWsLogsErrors:
    def test_no_log_file(self, monkeypatch):
        monkeypatch.setattr(ws_logs, "_find_current_process_log", lambda: None)
        app = _app([ws_logs.router])
        with TestClient(app) as client:
            with client.websocket_connect("/ws/logs") as ws:
                msg = ws.receive_json()
                assert msg["type"] == "error"

    def test_tail_file_exception(self, monkeypatch, tmp_path):
        from fastapi import WebSocketDisconnect

        log_file = tmp_path / "log.txt"
        log_file.write_text("x")
        monkeypatch.setattr(ws_logs, "_find_current_process_log", lambda: log_file)

        async def _boom(path, ws):
            raise RuntimeError("tail crashed")

        monkeypatch.setattr(ws_logs, "_tail_file", _boom)
        app = _app([ws_logs.router])
        with TestClient(app) as client:
            with client.websocket_connect("/ws/logs") as ws:
                # The meta frame goes out first, carrying the resolved
                # log path.
                m1 = ws.receive_json()
                assert m1["type"] == "meta"
                assert m1["path"] == str(log_file)
                # _tail_file raised → an error frame with the exception
                # text, then the socket closes.
                m2 = ws.receive_json()
                assert m2["type"] == "error"
                assert m2["text"] == "tail crashed"
                with pytest.raises(WebSocketDisconnect):
                    ws.receive_json()


# ── ws/runtime_graph deeper paths ───────────────────────────


class TestWsRuntimeGraphDeeper:
    async def test_subscribe_and_disconnect_cleanup(self):
        # Exercise the subscribed/snapshot path with a channel registered,
        # so sync_channel_observers walks at least one channel.
        t = await (
            TestTerrariumBuilder().with_creature("alice").with_channel("chat").build()
        )
        svc = LocalTerrariumService(t)
        try:
            app = _app([ws_rg.router], service=svc)
            with TestClient(app) as client:
                with client.websocket_connect("/ws/runtime/graph") as ws:
                    sub = ws.receive_json()
                    assert sub["type"] == "subscribed"
                    snap = ws.receive_json()
                    assert snap["type"] == "snapshot"
                    # Channel was registered → sync_channel_observers walked it.
                    assert "graphs" in snap["snapshot"]
        finally:
            await t.shutdown()

    async def test_endpoint_handles_exception(self, monkeypatch):
        from fastapi import WebSocketDisconnect

        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            # Patch the service-routed snapshot to raise so the
            # exception handler fires.  ``runtime_graph_stream`` reads
            # ``get_service()`` directly (not via Depends), so patch the
            # module-level lookup to hand back our instrumented svc.
            async def _boom():
                raise RuntimeError("snapshot crashed")

            monkeypatch.setattr(svc, "runtime_graph_snapshot", _boom)
            monkeypatch.setattr(ws_rg, "get_service", lambda: svc)
            app = _app([ws_rg.router], service=svc)
            with TestClient(app) as client:
                with client.websocket_connect("/ws/runtime/graph") as ws:
                    # The snapshot is built BEFORE the subscribed frame
                    # is sent, so a snapshot failure means the very
                    # first frame is the error frame (no subscribed).
                    err = ws.receive_json()
                    assert err["type"] == "error"
                    assert err["message"] == "snapshot crashed"
                    with pytest.raises(WebSocketDisconnect):
                        ws.receive_json()
        finally:
            await t.shutdown()
