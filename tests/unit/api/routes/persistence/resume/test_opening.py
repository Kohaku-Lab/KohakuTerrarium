"""A session is resumed while the server is still opening it."""

import asyncio
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from kohakuterrarium.api.deps import (
    get_present_service,
    get_service_factory,
    resolve_request_session_dir,
)
from kohakuterrarium.api.routes.persistence.resume import opening
from kohakuterrarium.api.routes.persistence.resume import resume as resume_mod
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.resume import resume_session
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from tests.helpers.waiting import wait_until


@pytest.fixture
async def world(tmp_path, monkeypatch):
    """A saved session, a client of a new server, and a gate its opening waits at."""
    async with Terrarium(session_dir=str(tmp_path)) as engine:
        session = await lifecycle.start_creature(
            LocalTerrariumService(engine), config=AgentConfig(name="alice")
        )
        path = Path(engine._session_stores[session.session_id].path)
    at_gate, gate = threading.Event(), threading.Event()
    really_open = SessionStore._open_tables

    def held(store):
        if Path(store.path) == path and not gate.is_set():
            at_gate.set()
            assert gate.wait(30)
        really_open(store)

    monkeypatch.setattr(SessionStore, "_open_tables", held)
    app = FastAPI()
    app.state.lab_mode = "standalone"
    app.include_router(resume_mod.router, prefix="/sessions")
    async with Terrarium(session_dir=str(tmp_path)) as engine:
        service = LocalTerrariumService(engine)
        app.dependency_overrides[get_service_factory] = lambda: lambda: service
        app.dependency_overrides[get_present_service] = lambda: service
        app.dependency_overrides[resolve_request_session_dir] = lambda: tmp_path
        restoring = asyncio.create_task(resume_session(service, path))
        await wait_until(at_gate.is_set)
        # An error in the app is an answer here, as it is for a real client.
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://kt") as client:
            yield engine, client, f"/sessions/{path.stem}/resume", gate, restoring
        gate.set()
        await restoring


async def test_it_waits_and_answers_with_the_session_that_was_opened(
    world, monkeypatch
):
    engine, client, url, gate, restoring = world
    tried = set()

    async def pause(_seconds):
        tried.add(asyncio.current_task())
        await asyncio.sleep(0.01)

    monkeypatch.setattr(opening, "asyncio", SimpleNamespace(sleep=pause))
    asked = [asyncio.create_task(client.post(f"{url}/preflight", json={}))]
    asked.append(asyncio.create_task(client.post(url, json={})))
    await wait_until(lambda: len(tried) == 2 or any(task.done() for task in asked))
    early = [task.result().text for task in asked if task.done()]
    assert not early
    gate.set()
    check, resumed = await asyncio.gather(*asked)
    assert (check.status_code, check.json()["ready"]) == (200, True)
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["instance_id"] == (await restoring).session_id
    assert len(engine.list_graphs()) == 1 and len(engine.list_creatures()) == 1


async def test_one_that_takes_too_long_is_named(world, monkeypatch):
    _, client, url, _, _ = world
    monkeypatch.setattr(opening, "OPENING_SECONDS", 0.1)
    for asked in (url, f"{url}/preflight"):
        answer = await client.post(asked, json={})
        assert answer.status_code == 503
        detail = answer.json()["detail"]
        assert detail["code"] == "session_opening"
        assert "still being opened" in detail["message"]
