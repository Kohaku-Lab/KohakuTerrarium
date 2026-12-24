"""The session routes over a real engine without accounts."""

from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2 import active, topology, wiring
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService


@pytest.fixture
async def kt(tmp_path):
    """``kt.http`` asks the routes, ``kt.engine`` is what they act on, and
    ``kt.start(name)`` starts a session of one creature and returns its id."""
    app, engine = FastAPI(), Terrarium(pwd=str(tmp_path))
    service = LocalTerrariumService(engine)
    app.dependency_overrides[get_service] = lambda: service
    app.include_router(active.router, prefix="/active")
    app.include_router(topology.router, prefix="/topology")
    app.include_router(wiring.router, prefix="/wiring")

    def config(name: str) -> str:
        folder = tmp_path / "creatures" / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "config.yaml").write_text(f"name: {name}\ninput: {{type: none}}\n")
        return str(folder)

    async def start(name: str) -> str:
        answer = await http.post("/active/creature", json={"config_path": config(name)})
        assert answer.status_code == 200, answer.text
        return answer.json()["session_id"]

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
        yield SimpleNamespace(
            http=http, engine=engine, service=service, config=config, start=start
        )
    await engine.shutdown()
