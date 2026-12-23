"""Unit tests for :mod:`kohakuterrarium.api.routes.sessions_v2.creatures.memory`."""

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2.creatures import memory
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig, InputConfig
from kohakuterrarium.studio.node import operations
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM


@pytest.fixture
async def client():
    operations.load()
    engine = Terrarium()
    agent = Agent(
        AgentConfig(name="alice", input=InputConfig(type="none")),
        llm=ScriptedLLM(["ok"]),
    )
    await engine.add_creature(Creature(creature_id="alice", name="alice", agent=agent))
    app = FastAPI()
    app.dependency_overrides[get_service] = lambda: LocalTerrariumService(engine)
    app.include_router(memory.router)
    graph = engine.get_creature("alice").graph_id
    transport = httpx.ASGITransport(app=app)
    base = f"http://test/{graph}/creatures/"
    async with httpx.AsyncClient(transport=transport, base_url=base) as found:
        yield found
    await engine.shutdown()


async def test_notes_are_read_written_and_deleted(client):
    first = (await client.get("alice/memory")).json()
    assert first["notes"] == [] and first["kept"]["kind"] == "project"
    assert first["kept"]["path"] and first["team"] is False
    body = {"name": "plan", "text": "one", "base": ""}
    saved = (await client.put("alice/memory", json=body)).json()
    assert saved["conflict"] is None
    assert (await client.put("alice/memory", json=body)).json()["conflict"]["text"] == (
        "one"
    )
    gone = (await client.put("alice/memory", json={"name": "plan"})).json()
    assert gone["notes"] == []
    body["where"] = "kept"
    saved = (await client.put("alice/memory", json=body)).json()
    assert [(n["name"], n["where"]) for n in saved["notes"]] == [("plan", "kept")]
    assert (await client.get("alice/memory")).json()["notes"] == saved["notes"]
    body |= {"where": "team", "text": "two"}
    saved = (await client.put("alice/memory", json=body)).json()
    assert [(n["text"], n["where"]) for n in saved["notes"]] == [
        ("two", "team"),
        ("one", "kept"),
    ]
    body["where"] = "elsewhere"
    assert (await client.put("alice/memory", json=body)).status_code == 400


async def test_a_bad_name_is_400_and_a_missing_creature_404(client):
    answer = await client.put("alice/memory", json={"name": " ", "text": "x"})
    assert (answer.status_code, "needs a name" in answer.text) == (400, True)
    assert (await client.get("ghost/memory")).status_code == 404
