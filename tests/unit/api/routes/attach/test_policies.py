"""The hints of what a page may look at, by the id of a creature or of its session."""

import pytest
from fastapi import FastAPI

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.attach import policies
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.machines.node_link import node_under_test
import httpx


@pytest.mark.parametrize("way", ["local", "cluster"])
async def test_the_inspector_asks_with_either_id(way):
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    alice = engine.get_creature("alice")
    async with node_under_test(engine, way) as node:
        app = FastAPI()
        app.include_router(policies.router)
        app.dependency_overrides[get_service] = lambda: node.service
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://kt") as web:

            async def ask(url):
                answer = await web.get(url)
                return set(answer.json().get("policies", [answer.status_code]))

            assert {"log", "trace"} <= await ask(f"/policies/{alice.creature_id}")
            for url in ("policies", "session_policies"):
                session = {"log", "observer", "trace"}
                assert session <= await ask(f"/{url}/{alice.graph_id}")
                # A host cannot tell a session that ended from one it has yet to hear of.
                unknown = {404} if way == "local" else set()
                assert await ask(f"/{url}/ghost") == unknown
