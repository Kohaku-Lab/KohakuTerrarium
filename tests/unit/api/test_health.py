"""``/healthz`` and ``/readyz``, as a proxy reads them."""

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.routes import health as health_route


@pytest.mark.parametrize(
    "mode, door_open, ready",
    [("standalone", False, True), ("lab-host", True, True), ("lab-host", False, False)],
)
def test_a_host_no_worker_can_reach_is_alive_but_not_ready(mode, door_open, ready):
    app = FastAPI()
    app.state.lab_mode = mode
    app.state.lab_door = SimpleNamespace(is_open=door_open)
    app.include_router(health_route.router)
    client = TestClient(app)
    assert client.get("/healthz").json() == {"status": "ok"}
    answer = client.get("/readyz")
    assert answer.status_code == (200 if ready else 503)
    assert answer.json()["status"] == ("ready" if ready else "not_ready")
