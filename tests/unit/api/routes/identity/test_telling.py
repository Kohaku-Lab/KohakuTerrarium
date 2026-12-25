"""What runs is told of a changed setting."""

import asyncio

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.identity import api_keys, telling
from kohakuterrarium.bootstrap import agent_init
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.node.apart.stopped import NodeStoppedError
from kohakuterrarium.llm.profiles.api_keys import get_api_key
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM


class _Apart:
    """A service whose creatures run in a process of their own."""

    def __init__(self, answer):
        self.answer = answer

    def connected_nodes(self):
        return ()

    async def node_call(self, name, args=None, *, node):
        assert (name, args, node) == ("creatures.reload_credentials", {}, "_host")
        return await self.answer()


async def test_a_node_that_is_away_holds_nobody_up(monkeypatch):
    monkeypatch.setattr(telling, "TELL_SECONDS", 0.05)

    async def two():
        return 2

    async def stopped():
        raise NodeStoppedError("it waits to be started")

    services = [_Apart(two), _Apart(stopped), _Apart(asyncio.Event().wait), _Apart(two)]
    asking = telling.tell_nodes(services, "creatures.reload_credentials")
    assert await asyncio.wait_for(asking, 2) == [2, 2]


class _KeyedLLM(ScriptedLLM):
    """A model that keeps the key it was made with, as those of the providers do."""

    key = "old"

    def reload_credentials(self) -> bool:
        before, self.key = self.key, get_api_key("openrouter")
        return self.key != before


async def test_a_running_model_uses_the_key_saved_since(monkeypatch):
    llm = _KeyedLLM([])
    monkeypatch.setattr(agent_init, "create_llm_provider", lambda *_args: llm)
    async with Terrarium() as engine:
        shortens = _KeyedLLM([])
        ann = await engine.add_creature(AgentConfig(name="ann"), session=False)
        ann.agent.compact_manager._llm = shortens
        app = FastAPI()
        app.include_router(api_keys.router)
        app.dependency_overrides[get_service] = lambda: LocalTerrariumService(engine)
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://kt") as client:
            asked = {"provider": "openrouter", "key": "new"}
            saved = await client.post("/keys", json=asked)
            assert saved.json()["rotated"] == 1, saved.text
            assert (llm.key, shortens.key) == ("new", "new")
            assert (await client.delete("/keys/openrouter")).json()["rotated"] == 1
            assert llm.key != "new"
