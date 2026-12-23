"""A whole session that is stopped or ended while the machine that runs it is away."""

from contextlib import asynccontextmanager
from dataclasses import replace

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.deps import get_service, resolve_request_session_dir
from kohakuterrarium.api.routes.persistence import open_sessions
from kohakuterrarium.api.routes.sessions_v2 import active
from kohakuterrarium.api.routes.sessions_v2.creatures import ctl
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.sessions import lifecycle
from tests.helpers.host_and_worker import host_and_worker
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


@asynccontextmanager
async def _page(one):
    app = FastAPI()
    app.dependency_overrides[get_service] = lambda: one.service
    app.dependency_overrides[resolve_request_session_dir] = lambda: one.sessions
    app.include_router(ctl.router, prefix="/sessions")
    app.include_router(open_sessions.router, prefix="/sessions")
    app.include_router(active.router, prefix="/active")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
        yield http


async def _session(one, name):
    """A creature of the worker in a session of its own."""
    session = await lifecycle.start_creature(
        one.service, config=AgentConfig(name=name), on_node="w1"
    )
    return one.engine.get_creature(session.creatures[0]["creature_id"])


async def _child(engine, name, parent, **where):
    return await engine.add_creature(
        AgentConfig(name=name), parent_creature_id=parent.creature_id, **where
    )


def _shown(one):
    """What the page is told of the machine: its sessions that stop, its creatures."""
    (away,) = one.service._record.absent_workers()
    return away["stopping"], away["creatures"]


def _saved(one, session_id):
    meta = read_session_meta(one.service.mirror.path_of(session_id))
    return bool(meta["conversation_open"]), meta["status"]


async def _is_done(one):
    await wait_until(lambda: not one.service._record.removed_creatures, timeout=10)


@pytest.mark.parametrize("restart", [False, True], ids=["same host", "next host"])
@pytest.mark.parametrize("end", [False, True], ids=["stop", "end"])
async def test_it_stops_when_its_machine_is_back(tmp_path, monkeypatch, end, restart):
    async with host_and_worker(tmp_path, monkeypatch) as one, _page(one) as http:
        first = await _session(one, "first")
        kid = await _child(one.engine, "kid", first, graph=first.graph_id)
        other = await _session(one, "other")
        await one.service.list_creatures()
        session_id = first.graph_id
        await wait_until(lambda: one.service.mirror.path_of(session_id).exists())
        rows = (await http.get("/sessions/open")).json()
        rows = rows if isinstance(rows, list) else rows["conversations"]
        (row,) = [row for row in rows if row["runtime_id"] == session_id]
        await one.leave()

        async def ask():
            if end:
                at = f"/sessions/open/{row['conversation_id']}/end"
                return await http.post(at)
            return await http.delete(f"/active/{session_id}")

        action = "end_session" if end else "stop_session"
        ids = {first.creature_id, kid.creature_id}
        asked = await ask()
        assert asked.status_code == 200, asked.text
        assert [one["machine"] for one in asked.json()["waiting"]] == ["w1"]
        stopping, creatures = _shown(one)
        assert stopping == {session_id: action}
        assert {c for c, held in creatures.items() if held == action} == ids

        # Both ways to take it back, for all of its creatures at once.
        kept = await http.post(f"/active/{session_id}/keep")
        assert kept.json() == {"kept": True}
        assert _shown(one)[0] == {}
        await ask()
        await http.post(f"/sessions/{session_id}/creatures/kid/start")
        assert _shown(one) == ({}, dict.fromkeys([*ids, other.creature_id], ""))

        await ask()
        assert first.is_running and kid.is_running
        if restart:
            await one.restart_host()
        await one.come_back()
        await wait_until(lambda: session_id not in one.engine._topology.graphs)
        await _is_done(one)
        assert not first.is_running and not kid.is_running and other.is_running
        assert _saved(one, session_id) == (
            (False, "completed") if end else (True, "paused")
        )
        listed = {row["session_id"] for row in (await http.get("/active")).json()}
        assert listed == {other.graph_id}


async def test_what_is_there_of_a_team_stops_at_once(tmp_path, monkeypatch):
    async with host_and_worker(tmp_path, monkeypatch) as one, _page(one) as http:
        here = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="lead")
        )
        lead = one.node.engine.get_creature(here.creatures[0]["creature_id"])
        far = await _child(one.engine, "far", lead)
        await one.service.list_creatures()
        await one.service.group.kin.settled()
        await one.leave()
        stopped = await http.delete(f"/active/{here.session_id}")
        assert [w["machine"] for w in stopped.json()["waiting"]] == ["w1"]
        assert not lead.is_running and far.is_running
        assert (await http.get("/active")).json() == []
        assert _shown(one)[0] == {far.graph_id: "stop_session"}
        await one.come_back()
        await wait_until(lambda: not far.is_running, timeout=10)
        await _is_done(one)


async def test_a_session_nobody_stopped_goes_on_with_what_joined_it(
    tmp_path, monkeypatch
):
    async with host_and_worker(tmp_path, monkeypatch) as one, _page(one) as http:
        first, other = await _session(one, "first"), await _session(one, "other")
        await one.service.list_creatures()
        await one.leave()
        await http.delete(f"/active/{first.graph_id}")
        await one.engine.connect(first.creature_id, other.creature_id, channel="talk")
        assert first.graph_id == other.graph_id
        await one.come_back()
        await wait_until(lambda: not first.is_running, timeout=10)
        await _is_done(one)
        assert other.is_running


@pytest.mark.parametrize("resumed", [False, True])
async def test_one_that_ended_with_its_machine_is_only_marked(
    tmp_path, monkeypatch, resumed
):
    async with host_and_worker(tmp_path, monkeypatch) as one, _page(one) as http:
        first = await _session(one, "first")
        session_id = first.graph_id
        await one.service.list_creatures()
        await wait_until(lambda: one.service.mirror.path_of(session_id).exists())
        await one.leave()
        await http.post(f"/active/{session_id}/end")
        # As if another process of the machine had run it then.
        notes = one.service._record.removed_creatures
        (note,) = notes.everything()
        notes.add(replace(note, process="an earlier one"))
        if not resumed:
            await one.engine.remove_creature(first)
        await one.come_back()
        await _is_done(one)
        assert first.is_running is resumed
        assert _saved(one, session_id)[0] is resumed
