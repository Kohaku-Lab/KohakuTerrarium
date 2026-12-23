"""ktui attached to a team with a creature on a machine that is away."""

import asyncio
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2 import active, topology
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    command,
    ctl,
    memory,
    state,
    waiting,
)
from kohakuterrarium.builtins.ktui.absence import absence_of
from kohakuterrarium.builtins.ktui.remote import RemoteSession
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.studio.sessions import lifecycle
from tests.helpers.host_and_worker import host_and_worker
from tests.helpers.waiting import wait_until


@asynccontextmanager
async def _page(service):
    app = FastAPI()
    app.dependency_overrides[get_service] = lambda: service
    for routes in (ctl, command, memory, state, waiting):
        app.include_router(routes.router, prefix="/api/sessions")
    app.include_router(active.router, prefix="/api/sessions/active")
    app.include_router(topology.router, prefix="/api/sessions/topology")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
        yield http


async def test_a_terminal_attached_to_the_team_keeps_the_one_that_is_away(
    tmp_path, monkeypatch
):
    async with (
        host_and_worker(tmp_path, monkeypatch) as one,
        _page(one.service) as http,
    ):
        lead = await one.service.add_creature(
            AgentConfig(name="lead"), is_privileged=True
        )
        there = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="far"), on_node="w1"
        )
        far = one.engine.get_creature(there.creatures[0]["creature_id"])
        far.is_privileged, far.parent_creature_id = False, lead.creature_id
        await one.service.list_creatures()
        await one.service.group.kin.settled()
        told = []
        session = RemoteSession("http://kt", lead.graph_id)
        await session.http.aclose()
        session.http, session.on_state = http, lambda level, text: told.append(text)
        await session.open()
        shown = session.creatures[far.creature_id]
        assert absence_of(shown) is None

        await one.leave()
        # One that is opened now, and one that was open.
        late = RemoteSession("http://kt", lead.graph_id)
        await late.http.aclose()
        late.http = http
        await late.open()
        assert absence_of(late.creatures[far.creature_id]).machine == "w1"
        await session.refresh_creatures()
        assert absence_of(shown).since and not absence_of(shown).held
        assert await session.engine.stop(far.creature_id)
        assert absence_of(shown).stop_waits
        await session.engine.start(far.creature_id)
        assert not absence_of(shown).stop_waits

        await shown.agent.inject_input("hello", pending_id="m1")
        await wait_until(lambda: any("not on w1 yet" in text for text in told))
        await shown.agent.inject_input("never mind", pending_id="m2")

        async def held():
            at = f"/api/sessions/{lead.graph_id}/creatures/far/input"
            return [row["event_id"] for row in (await http.get(at)).json()["inputs"]]

        await wait_until(lambda: len(told) == 2)
        assert await held() == ["m1", "m2"]
        shown.agent.cancel_pending("m2")
        await asyncio.gather(*session._tasks)
        assert await held() == ["m1"]

        shown.agent.remote_env = None
        await one.come_back()
        await one.service.list_creatures()
        await session.refresh_creatures()
        assert absence_of(shown) is None
        await wait_until(lambda: shown.agent.remote_env is not None)
