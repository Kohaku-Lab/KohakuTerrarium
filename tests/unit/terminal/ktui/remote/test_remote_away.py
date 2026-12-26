"""ktui attached to a team with a creature on a machine that is away."""

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.deps import get_service, get_service_factory
from kohakuterrarium.api.routes.machines import status as lab_status
from kohakuterrarium.api.routes.metrics import read_metrics
from kohakuterrarium.api.routes.sessions_v2 import active, topology
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    chat,
    command,
    ctl,
    memory,
    state,
    waiting,
)
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.modules.output.questions.model import version_id
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terminal.ktui.history.turns import is_open
from kohakuterrarium.terminal.ktui.pages.graph.picture import resting
from kohakuterrarium.terminal.ktui.remote import servers
from kohakuterrarium.terminal.ktui.remote.absence import absence_in, absence_of
from kohakuterrarium.terminal.ktui.remote.errors import NotRunning
from kohakuterrarium.terminal.ktui.remote.proxies import RemoteCreature
from kohakuterrarium.terminal.ktui.remote.session import RemoteSession
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.waiting import wait_until


@asynccontextmanager
async def _page(service):
    app = FastAPI()
    app.dependency_overrides[get_service] = service
    app.dependency_overrides[get_service_factory] = lambda: service
    for routes in (chat, ctl, command, memory, state, waiting):
        app.include_router(routes.router, prefix="/api/sessions")
    app.state.lab_mode, app.state.lab_bind = "lab-host", ""
    app.include_router(lab_status.router, prefix="/api/lab")
    app.include_router(active.router, prefix="/api/sessions/active")
    app.include_router(topology.router, prefix="/api/sessions/topology")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
        yield http


def _marks(creature):
    """How the graph and the lists show it: mark, tone and word."""
    return {resting(SimpleNamespace(creature=creature, agent=creature.agent))}


@asynccontextmanager
async def _kept_open(http):
    yield http


async def test_a_terminal_attached_to_the_team_keeps_the_one_that_is_away(
    tmp_path, monkeypatch
):
    async with (
        host_and_worker(tmp_path, monkeypatch) as one,
        _page(lambda: one.service) as http,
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
        # The team is one graph, seen from any of its creatures.
        team = session.engine.get_graph(shown.graph_id)
        assert set(team.creature_ids) == {lead.creature_id, far.creature_id}

        async def calls():
            counters = (await read_metrics(one.service))["counters"]
            return sum(counters.get("llm_calls_total", {}).values())

        before = await calls()
        assert (await far.run("where are you", timeout=5)).ok
        # Creatures here and there run in one process, whose numbers count once.
        assert await calls() == before + 1
        at = f"/api/sessions/{lead.graph_id}/creatures"
        renamed = await http.post(
            f"/api/sessions/active/agents/{far.creature_id}/rename",
            json={"name": "distant"},
        )
        assert renamed.status_code == 200, renamed.text

        async def page(of):
            return await http.get(f"{at}/{of}/history", params={"shared_paths": True})

        question = OutputEvent(
            type="ask_text",
            id=version_id("q_c01055", 1),
            interactive=True,
            payload={"prompt": "Which colour?", "wait": True},
        )
        asking = asyncio.create_task(far.agent.output_router.emit_and_wait(question))
        ends = far.agent.session_store.event_ends
        begun = ends()
        await wait_until(lambda: ends() != begun)
        live = (await page("distant")).json()
        assert (await read_metrics(one.service))["not_counted"] == []
        written = ends()
        copy = one.service.mirror.store_for(there.session_id)
        await wait_until(lambda: copy.event_ends() == written)

        await one.leave()
        # The server answers from its copy, under any name, and from there it goes on.
        for name in ("distant", "far", far.creature_id):
            kept = (await page(name)).json()
            assert kept["events"] == live["events"]
            assert kept["history_page"] == live["history_page"]
        event_id = live["events"][0]["event_id"]
        found = await http.get(f"{at}/distant/events/{event_id}")
        assert found.json()["event"]["event_id"] == event_id
        # One that is opened now, and one that was open.
        late = RemoteSession("http://kt", lead.graph_id)
        await late.http.aclose()
        late.http = http
        await late.open()
        unseen = late.creatures[far.creature_id]
        assert absence_of(unseen).machine == "w1"
        said = [e.get("content") for e in await late.history(unseen)]
        assert "where are you" in said
        await session.refresh_creatures()
        assert absence_of(shown).since and not absence_of(shown).held
        assert "w1 is away" in absence_of(shown).kept
        assert await session.engine.stop(far.creature_id)
        assert absence_of(shown).stop_waits
        await session.engine.start(far.creature_id)
        assert not absence_of(shown).stop_waits

        # A question it asked before is answered at once, and no terminal asks it again.
        assert (await read_metrics(one.service))["not_counted"] == ["w1"]
        reply = UIReply(question.id, "submit", {"text": "green"})
        shown.agent.output_router.submit_reply_with_status(reply)
        await asyncio.gather(*session._tasks)
        assert told.pop() == "w1 gets the answer once it is back"
        [answer] = (await http.get(f"{at}/far/input")).json()["answers"]
        assert (answer["event_id"], answer["machine"]) == (question.id, "w1")
        await late.history(unseen)
        assert unseen.agent.session_store.answered == {question.id}
        assert not asking.done()

        await shown.agent.inject_input("hello", pending_id="m1")
        await wait_until(lambda: any("not on w1 yet" in text for text in told))
        await shown.agent.inject_input("never mind", pending_id="m2")

        async def held():
            rows = (await http.get(f"{at}/far/input")).json()["inputs"]
            return [row["event_id"] for row in rows]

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
        assert (await asyncio.wait_for(asking, 10)).values == {"text": "green"}
        assert (await http.get(f"{at}/far/input")).json()["answers"] == []


async def test_a_turn_that_goes_on_while_the_line_breaks_for_a_moment_is_still_open(
    tmp_path, monkeypatch
):
    """Else ktui draws the call that runs as one that has no result."""
    async with (
        host_and_worker(tmp_path, monkeypatch) as one,
        _page(lambda: one.service) as http,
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
        far.agent.llm = far.agent.controller.llm = slow = ScriptedLLM(
            [ScriptEntry("word " * 40, delay_per_chunk=0.1, chunk_size=5)]
        )
        session = RemoteSession("http://kt", lead.graph_id)
        await session.http.aclose()
        session.http = http
        await session.open()
        shown = session.creatures[far.creature_id]
        turn = asyncio.create_task(far.run("count", timeout=30))
        await wait_until(lambda: slow.call_count)
        # As with a socket to the host, which stays up all the time.
        session.connected = True
        await one.leave()
        await session.refresh_creatures()
        assert absence_of(shown) is not None
        await one.come_back()
        await one.service.list_creatures()
        await session.refresh_creatures()
        assert absence_of(shown) is None and not turn.done()
        assert is_open(shown.agent)
        turn.cancel()


async def test_a_session_on_an_absent_machine_says_where_it_is(tmp_path, monkeypatch):
    """Also of a server that was started again meanwhile."""
    async with (
        host_and_worker(tmp_path, monkeypatch) as one,
        _page(lambda: one.service) as http,
    ):
        far = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="far"), on_node="w1"
        )
        copy = one.service.mirror.path_of(far.session_id)
        await wait_until(lambda: copy.exists(), timeout=10)
        open_one = RemoteSession("http://kt", far.session_id)
        await open_one.http.aclose()
        open_one.http = http
        await open_one.open()
        (shown,) = open_one.creatures.values()
        await one.leave()
        words = r"runs on w1 · away since \d\d:\d\d · the session is there again"
        for _host in range(2):
            terminal = RemoteSession("http://kt", far.session_id)
            await terminal.http.aclose()
            terminal.http = http
            with pytest.raises(NotRunning, match=words):
                await terminal.open()
            with pytest.raises(NotRunning):
                await open_one.refresh_creatures()
            assert _marks(shown) == {("–", "muted", str(absence_of(shown)))}
            assert absence_of(shown).machine == "w1"
            await one.restart_host()
        await one.come_back()
        await wait_until(lambda: lifecycle.list_sessions(one.service), timeout=10)
        await terminal.open()
        assert [c.name for c in terminal.creatures.values()] == ["far"]
        await open_one.refresh_creatures()
        assert _marks(shown) == {("◯", "running", "idle")}


async def test_stopping_a_session_whose_machine_is_away_says_that_it_waits(
    tmp_path, monkeypatch
):
    async with (
        host_and_worker(tmp_path, monkeypatch) as one,
        _page(lambda: one.service) as http,
    ):
        far = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="far"), on_node="w1"
        )
        await one.service.list_creatures()
        monkeypatch.setattr(servers, "client_of", lambda _url: _kept_open(http))
        await one.leave()
        error, later = await servers.stop_session("http://kt", far.session_id)
        assert error is None and "on w1 stops once it is back" in later
        (away,) = one.service._record.absent_workers()
        ((_creature, held),) = away["creatures"].items()
        there = absence_in({"away_since": 1, "home_node": "w1", "held": held})
        assert there.stop_waits and there.later == "stops once it is back"
        await one.come_back()
        await wait_until(lambda: not one.service._record.removed_creatures, timeout=10)
        error, later = await servers.stop_session("http://kt", far.session_id)
        assert "404" in error and not later
        attached = RemoteSession("http://kt", far.session_id)
        await attached.http.aclose()
        attached.http = http
        shown = RemoteCreature(attached, {"creature_id": "far", "name": "far"})
        attached.creatures["far"] = shown
        assert _marks(shown) == {("◯", "running", "idle")}
        said = []
        attached.on_state = lambda _level, text: said.append(text)
        for _ in range(2):
            with pytest.raises(NotRunning):
                await attached.refresh_creatures()
        assert said == ["this session does not run in the server now"]
        assert not attached.running
        assert _marks(shown) == {("●", "muted", "stopped")}
