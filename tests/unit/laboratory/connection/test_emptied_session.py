"""A session whose last creature is removed, on the server's machine and a worker."""

import asyncio

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.deps import (
    get_service,
    get_service_factory,
    resolve_request_session_dir,
)
from kohakuterrarium.api.routes.persistence import saved
from kohakuterrarium.api.routes.persistence.lists import open_sessions
from kohakuterrarium.api.routes.persistence.resume import resume
from kohakuterrarium.api.routes.sessions_v2 import active
from kohakuterrarium.studio.sessions import lifecycle
from tests.helpers.machines.host_and_worker import host_and_worker

pytestmark = pytest.mark.timeout(60)


def _page(one):
    app = FastAPI()
    app.dependency_overrides[get_service] = lambda: one.service
    app.dependency_overrides[get_service_factory] = lambda: lambda: one.service
    app.dependency_overrides[resolve_request_session_dir] = lambda: one.sessions
    app.include_router(open_sessions.router, prefix="/sessions")
    app.include_router(resume.router, prefix="/sessions")
    app.include_router(saved.router, prefix="/sessions")
    app.include_router(active.router, prefix="/active")
    transport = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(transport=transport, base_url="http://kt")


async def _rows(http):
    answer = await http.get("/sessions", params={"refresh": "true"})
    return {
        row["name"]: (row["status"], row["stop_reason"])
        for row in answer.json()["sessions"]
    }


@pytest.mark.parametrize("where", ["_host", "w1", "w1 away"])
async def test_it_is_stopped_everywhere_and_opens_again(tmp_path, monkeypatch, where):
    machine = where.split()[0]
    folder = tmp_path / "scout"
    folder.mkdir()
    (folder / "config.yaml").write_text("name: scout\nsystem_prompt: x\n")
    async with host_and_worker(tmp_path, monkeypatch) as one, _page(one) as http:
        start = {"config_path": str(folder), "on_node": machine}
        made = (await http.post("/active/creature", json=start)).json()
        session_id = made["session_id"]
        creature_id = made["creatures"][0]["creature_id"]
        if where.endswith("away"):
            await one.leave()
        gone = await http.delete(f"/active/{session_id}/creatures/{creature_id}")
        assert gone.status_code == 200, gone.text
        if where.endswith("away"):
            await one.come_back()

        async with asyncio.timeout(30):
            # A busy machine says later than the copy that it runs it no more.
            while (await http.get("/active")).json() or [
                *(await _rows(http)).values()
            ] != [("paused", "user")]:
                await asyncio.sleep(0.05)
        opened = (await http.get("/sessions/open")).json()
        assert [row["status"] for row in opened] == ["paused"]
        [name] = await _rows(http)
        back = await http.post(f"/sessions/{name}/resume")
        assert back.status_code == 200, back.text
        [session] = lifecycle.list_sessions(one.service)
        found = await lifecycle.get_session_async(one.service, session.session_id)
        assert [(c["name"], c["running"]) for c in found.creatures] == [("scout", True)]
