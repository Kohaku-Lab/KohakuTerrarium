"""Node routing and error handling for creature discovery."""

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.catalog.creatures import scan as creatures_scan


class _CatalogSender:
    def __init__(self, response):
        self.response = response
        self.requests = []

    async def request(self, **kwargs):
        self.requests.append(kwargs)
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def _client(sender):
    app = FastAPI()
    app.include_router(creatures_scan.router, prefix="/creatures")
    app.dependency_overrides[get_service] = lambda: SimpleNamespace(
        host=sender, connected_nodes=lambda: ("_host", "worker")
    )
    return TestClient(app)


def test_another_machine_lists_its_own_creatures():
    entries = [
        {"name": "worker-only", "path": "@worker/creatures/general", "description": ""}
    ]
    sender = _CatalogSender({"creatures": entries})
    response = _client(sender).get("/creatures", params={"on_node": "worker"})
    assert response.status_code == 200
    assert response.json() == entries


def test_disconnected_node_does_not_fall_back_to_host():
    sender = _CatalogSender({"creatures": []})
    response = _client(sender).get("/creatures", params={"on_node": "missing"})
    assert response.status_code == 404
    assert "missing" in response.json()["detail"]
    assert sender.requests == []


@pytest.mark.parametrize(
    "payload",
    [
        TimeoutError("worker timed out"),
        {"error": {"kind": "unknown_type", "message": "unsupported creatures"}},
        {"error": "invalid response"},
        {"creatures": None},
        None,
    ],
)
def test_discovery_failure_is_explicit(payload):
    response = _client(_CatalogSender(payload)).get(
        "/creatures", params={"on_node": "worker"}
    )
    assert response.status_code == 502
    assert "worker" in response.json()["detail"]
