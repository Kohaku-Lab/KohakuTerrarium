"""``/healthz``, ``/readyz`` and the state of the laboratory, as a proxy and a page read them."""

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import set_service, shared_node
from kohakuterrarium.api.routes import health as health_route
from kohakuterrarium.api.routes.machines import status as lab_status_route
from kohakuterrarium.terrarium.multi_node.record import HostRecord

BIND = "127.0.0.1:8100"


@pytest.fixture(autouse=True)
def _own_node():
    set_service(None)
    yield
    set_service(None)


def _client(mode: str, door_open: bool) -> TestClient:
    app = FastAPI()
    app.state.lab_mode = mode
    app.state.lab_bind = BIND
    app.state.lab_door = SimpleNamespace(is_open=door_open)
    app.include_router(health_route.router)
    app.include_router(lab_status_route.router, prefix="/api/lab")
    return TestClient(app)


@pytest.mark.parametrize(
    "mode, door_open, ready, bind",
    [
        ("standalone", False, True, None),
        ("lab-host", True, True, BIND),
        ("lab-host", False, False, BIND),
    ],
)
def test_a_host_no_worker_can_reach_is_alive_but_not_ready(
    mode, door_open, ready, bind
):
    client = _client(mode, door_open)
    assert client.get("/healthz").json() == {"status": "ok"}
    answer = client.get("/readyz")
    assert answer.status_code == (200 if ready else 503)
    assert answer.json()["status"] == ("ready" if ready else "not_ready")
    status = client.get("/api/lab/status").json()
    assert (status["mode"], status["lab_bind"]) == (mode, bind)
    assert status["clients"] == status["away"] == []


def test_a_worker_that_left_is_listed_as_away(monkeypatch):
    node = shared_node()
    monkeypatch.setattr(node.laboratory, "alive_clients", lambda: {"w2"})
    node.service._record = HostRecord(
        away={"cat": ("w1", "g1"), "g1": ("w1", "g1")}, left={"w1": 12.5}
    )
    body = _client("lab-host", True).get("/api/lab/status").json()
    assert [one["node_id"] for one in body["clients"]] == ["w2"]
    assert body["away"] == [
        {
            "node_id": "w1",
            "last_seen": 12.5,
            "sessions": ["g1"],
            "removed": [],
            "creatures": {},
            "stopping": {},
        }
    ]
