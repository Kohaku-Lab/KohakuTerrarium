"""Routes a client can start without waiting for them to finish."""

import asyncio

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.routes.persistence.resume import coordinator
from kohakuterrarium.api.routes.persistence.resume.coordinator import detachable
from kohakuterrarium.utils.progress import report_progress


class Body(BaseModel):
    label: str = ""


def _app(release: asyncio.Event, calls: list[str]) -> FastAPI:
    app = FastAPI()

    @app.post("/things/{thing}")
    @detachable
    async def make(thing: str, body: Body, loud: bool = False):
        calls.append(thing)
        report_progress("building", 1, 4)
        await release.wait()
        if thing == "bad":
            raise HTTPException(status_code=400, detail="no such config")
        return {"thing": thing, "label": body.label, "loud": loud}

    return app


@pytest.fixture
def quick_grace(monkeypatch):
    monkeypatch.setattr(coordinator, "GRACE_SECONDS", 0.05)


@pytest.mark.asyncio
async def test_default_request_waits_and_returns_the_handler_result(quick_grace):
    release, calls = asyncio.Event(), []
    release.set()
    transport = ASGITransport(app=_app(release, calls))
    async with AsyncClient(transport=transport, base_url="http://t") as client:
        response = await client.post(
            "/things/a", json={"label": "x"}, params={"loud": "true"}
        )
    assert response.status_code == 200
    assert response.json() == {"thing": "a", "label": "x", "loud": True}


@pytest.mark.asyncio
async def test_detached_request_runs_once_and_is_read_by_its_operation(quick_grace):
    release, calls = asyncio.Event(), []
    transport = ASGITransport(app=_app(release, calls))
    async with AsyncClient(transport=transport, base_url="http://t") as client:
        started = await client.post(
            "/things/a", json={"label": "x"}, params={"wait": "false"}
        )
        assert started.status_code == 202
        running = started.json()
        assert (running["phase"], running["done"], running["total"]) == (
            "building",
            1,
            4,
        )
        read = {"operation": running["operation"]}
        # Reading on never starts the handler again, whatever body comes with it.
        assert (await client.post("/things/a", json={}, params=read)).status_code == 202
        release.set()
        done = await client.post("/things/a", json={}, params=read)
        assert done.status_code == 200
        assert done.json() == {"thing": "a", "label": "x", "loud": False}
        assert calls == ["a"]
        unknown = await client.post("/things/a", json={}, params={"operation": "x"})
        assert unknown.status_code == 404


@pytest.mark.asyncio
async def test_detached_failure_reaches_the_reader_with_its_status(quick_grace):
    release, calls = asyncio.Event(), []
    transport = ASGITransport(app=_app(release, calls))
    async with AsyncClient(transport=transport, base_url="http://t") as client:
        started = await client.post("/things/bad", json={}, params={"wait": "false"})
        assert started.status_code == 202
        release.set()
        await asyncio.sleep(0.05)
        failed = await client.post(
            "/things/bad", json={}, params={"operation": started.json()["operation"]}
        )
    assert failed.status_code == 400
    assert failed.json()["detail"] == "no such config"


@pytest.mark.asyncio
async def test_two_detached_requests_are_two_operations(quick_grace):
    release, calls = asyncio.Event(), []
    transport = ASGITransport(app=_app(release, calls))
    async with AsyncClient(transport=transport, base_url="http://t") as client:
        first = await client.post("/things/a", json={}, params={"wait": "false"})
        second = await client.post("/things/a", json={}, params={"wait": "false"})
        release.set()
    assert first.json()["operation"] != second.json()["operation"]
    assert calls == ["a", "a"]


def test_slow_session_routes_can_be_started_without_waiting():
    paths = create_app().openapi()["paths"]
    detachable_routes = [
        ("/api/sessions/{session_name}/resume", "post"),
        ("/api/sessions/restore-state/retry", "post"),
        ("/api/sessions/active/creature", "post"),
        ("/api/sessions/active/terrarium", "post"),
        ("/api/sessions/active/agents", "post"),
        ("/api/sessions/active/terrariums", "post"),
        ("/api/sessions/active/agents/{creature_id}", "delete"),
        ("/api/sessions/active/terrariums/{session_id}", "delete"),
        ("/api/sessions/active/{session_id}/end", "post"),
        ("/api/sessions/active/{session_id}", "delete"),
        ("/api/sessions/active/{session_id}/creatures", "post"),
        ("/api/sessions/active/{session_id}/recipes", "post"),
        ("/api/sessions/active/{session_id}/creatures/{creature_id}", "delete"),
        ("/api/sessions/open/{conversation_id}/end", "post"),
        ("/api/sessions/{session_name}", "delete"),
        ("/api/sessions/{session_id}/creatures/{creature_id}/command", "post"),
        ("/api/app/open-session", "post"),
    ]
    for path, method in detachable_routes:
        names = {param["name"] for param in paths[path][method].get("parameters", [])}
        assert {"wait", "operation"} <= names, (path, method)
    # A quick read gains neither parameter.
    quick = paths["/api/sessions/active"]["get"].get("parameters", [])
    assert not {"wait", "operation"} & {param["name"] for param in quick}
