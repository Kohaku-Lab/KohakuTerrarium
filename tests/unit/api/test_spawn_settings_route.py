"""Unit tests for ``GET`` / ``PUT /api/settings/spawn``."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.routes.identity.teams.spawn import router
from kohakuterrarium.terrarium.spawn.settings import SpawnSettings, load_settings


def test_the_limits_of_the_kt_are_read_and_changed():
    app = FastAPI()
    app.include_router(router, prefix="/api/settings")
    client = TestClient(app)
    url = "/api/settings/spawn"
    assert client.get(url).json() == {"first": 16, "ratio": 0.5}
    answer = client.put(url, json={"first": "unlimited", "other": 3})
    assert (
        answer.json() == {"first": "unlimited", "ratio": 0.5} == client.get(url).json()
    )
    refused = client.put(url, json={"ratio": 7})
    assert refused.status_code == 400 and "spawn.ratio" in refused.json()["detail"]
    assert load_settings() == SpawnSettings("unlimited", 0.5)
