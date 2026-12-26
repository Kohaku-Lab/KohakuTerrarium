"""A whole session that is stopped or ended while the machine that runs it is away."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.deps import (
    get_present_service,
    get_service,
    get_service_factory,
    resolve_request_session_dir,
)
from kohakuterrarium.api.node import take_in
from kohakuterrarium.api.routes.persistence.lists import open_sessions
from kohakuterrarium.api.routes.persistence.resume import resume
from kohakuterrarium.api.routes.persistence.resume.absent import bring_back
from kohakuterrarium.api.routes.sessions_v2 import active
from kohakuterrarium.api.routes.sessions_v2.creatures import ctl
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.manage.change import sessions
from kohakuterrarium.studio.manage.change.subject import Subject
from kohakuterrarium.studio.persistence.resume import running
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.multi_node.away.stopped_sessions import stop_later
from kohakuterrarium.terrarium.multi_node.record import (
    held_before,
    put_back,
    resumed_on,
)
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.terrarium.session.unload import unload_session_graph
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


@asynccontextmanager
async def _page(one):
    app = FastAPI()
    app.dependency_overrides[get_service] = lambda: one.service
    app.dependency_overrides[get_present_service] = lambda: one.service
    app.dependency_overrides[get_service_factory] = lambda: lambda: one.service
    app.dependency_overrides[resolve_request_session_dir] = lambda: one.sessions
    app.include_router(ctl.router, prefix="/sessions")
    app.include_router(open_sessions.router, prefix="/sessions")
    app.include_router(active.router, prefix="/active")
    app.include_router(resume.router, prefix="/sessions")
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


async def test_a_stop_given_as_the_machine_comes_back_needs_no_page(
    tmp_path, monkeypatch
):
    """The machine has listed what it runs already, and nobody asks for a list again."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        first = await _session(one, "first")
        await one.service.list_creatures(nodes={"w1"})
        await one.leave()
        await one.come_back()
        record = one.service._record
        await wait_until(
            lambda: "w1" in record.listed and "w1" not in record.joining, timeout=10
        )
        stop_later(one.service, first.graph_id, "w1", end=False)
        await wait_until(lambda: first.creature_id not in one.engine, timeout=15)
        await _is_done(one)


@pytest.mark.parametrize("restart", [False, True], ids=["same host", "next host"])
@pytest.mark.parametrize("end", [False, True], ids=["stop", "end"])
async def test_it_stops_when_its_machine_is_back(tmp_path, monkeypatch, end, restart):
    async with host_and_worker(tmp_path, monkeypatch) as one, _page(one) as http:
        first = await _session(one, "first")
        kid = await _child(one.engine, "kid", first, graph=first.graph_id)
        other = await _session(one, "other")
        await one.service.list_creatures(nodes={"w1"})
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


@pytest.mark.parametrize("when", ["noted", "being stopped", "stopped meanwhile"])
async def test_one_that_is_resumed_as_its_machine_stops_it_runs(
    tmp_path, monkeypatch, when
):
    """Whoever resumes it last wants it to run, however far the stop is."""
    async with host_and_worker(tmp_path, monkeypatch) as one, _page(one) as http:
        first = await _session(one, "first")
        await one.service.list_creatures(nodes={"w1"})
        session_id, group = first.graph_id, one.service.group
        await wait_until(lambda: one.service.mirror.path_of(session_id).exists())
        stop, begun, go_on = group.stop_session, asyncio.Event(), asyncio.Event()

        async def slowly(*what):
            begun.set()
            await go_on.wait()
            await stop(*what)

        monkeypatch.setattr(group, "stop_session", slowly)
        await one.leave()
        assert (await http.delete(f"/active/{session_id}")).json()["waiting"]
        if when == "noted":
            go_on.set()
            notes = one.service._record.removed_creatures
            await notes.lock.acquire()
        await one.come_back()
        await wait_until(lambda: session_id in graph_homes(one.service), timeout=10)
        if when != "noted":
            await wait_until(begun.is_set, timeout=10)
        if when == "stopped meanwhile":
            read = running.get_session_async

            async def late(service, graph_id):
                go_on.set()
                await _is_done(one)
                return await read(service, graph_id)

            monkeypatch.setattr(running, "called_off", _nothing_to_call_off)
            monkeypatch.setattr(running, "get_session_async", late)
        if when == "being stopped":
            look = running.where_running

            async def seen(*where):
                found = await look(*where)
                go_on.set()
                return found

            monkeypatch.setattr(running, "where_running", seen)
        at = f"/sessions/{session_id}/resume"
        answer = await http.post(at, json={"on_node": "w1"})
        go_on.set()
        assert answer.status_code == 200, answer.text
        if when == "noted":
            notes.lock.release()
        await _is_done(one)
        await one.service.list_creatures(nodes={"w1"})
        (creature,) = one.engine.list_creatures()
        assert creature.is_running and creature.graph_id == session_id


async def _nothing_to_call_off(*_which):
    return False


@asynccontextmanager
async def _team_apart(tmp_path, monkeypatch):
    """A leader on this computer, and one of its team on the machine that is away."""
    async with host_and_worker(tmp_path, monkeypatch) as one, _page(one) as http:
        here = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="lead")
        )
        lead = one.node.engine.get_creature(here.creatures[0]["creature_id"])
        far = await _session(one, "far")
        # As one that a creature made: a privileged one is changed by the user alone.
        far.is_privileged = False
        await one.service.connect(lead.creature_id, far.creature_id, channel="talk")
        await one.service.list_creatures(nodes={"w1"})
        await one.service.group.kin.settled()
        copy = one.service.mirror.path_of(far.graph_id)
        await wait_until(lambda: copy.exists(), timeout=10)
        await one.leave()
        yield one, http, lead, far


@pytest.mark.parametrize("by", ["lead", "far"])
async def test_what_is_there_of_a_team_stops_at_once(tmp_path, monkeypatch, by):
    async with _team_apart(tmp_path, monkeypatch) as (one, http, lead, far):
        session_id = (lead if by == "lead" else far).graph_id
        stopped = await http.delete(f"/active/{session_id}")
        assert [w["machine"] for w in stopped.json()["waiting"]] == ["w1"]
        assert not lead.is_running and far.is_running
        assert (await http.get("/active")).json() == []
        assert _shown(one)[0] == {far.graph_id: "stop_session"}
        await one.come_back()
        await wait_until(lambda: not far.is_running, timeout=10)
        await _is_done(one)


@pytest.mark.parametrize("first", ["host", "worker"])
@pytest.mark.parametrize("asked", ["end", "end and keep", "stop", "pause", "remove"])
async def test_what_was_asked_of_an_away_part_wins_over_its_return(
    tmp_path, monkeypatch, asked, first
):
    """Its process ended and the host is another one, so only the files know the team."""
    async with _team_apart(tmp_path, monkeypatch) as (one, http, lead, far):
        session_id, saved = far.graph_id, Path(lead.agent.session_store.path)
        await one.service.saved_teams.settled()
        await unload_session_graph(one.engine, session_id)
        one.client._instance = "the next process"
        await one.restart_host()
        adopted = []
        adopt = one.engine.adopt_session

        async def seen(*args, **how):
            adopted.append(session_id)
            return await adopt(*args, **how)

        async def boot():
            """What a host that starts does with the session that ran on it."""
            await resume_session(one.service, saved, restore_runs=False)
            await bring_back(one.service, saved)
            await one.service.group.kin.settled()

        monkeypatch.setattr(one.engine, "adopt_session", seen)
        await boot()
        (away,) = one.service._record.absent_workers()
        assert away["sessions"] == [session_id]
        at = f"/sessions/{session_id}/creatures/{far.creature_id}"
        match asked:
            case "stop":
                assert (await http.post(f"{at}/stop")).json()["waiting"]
            case "pause":
                (lead,) = one.node.engine.list_creatures()
                tool = lead.agent.registry.get_tool("group_control_node")
                context = lead.agent.executor._build_tool_context()
                args = {"creature_id": "far", "action": "pause"}
                done = await tool.execute(args, context=context)
                assert not done.error, done.error
            case "remove":
                done = await http.delete(f"/active{at.removeprefix('/sessions')}")
                assert done.status_code == 200, done.text
            case _:
                assert lifecycle.end_absent_part(one.service, session_id)
        if asked == "end and keep":
            kept = await http.post(f"/active/{session_id}/keep")
            assert kept.json() == {"kept": True}

        comes_back = asked not in ("end", "remove")
        works = {"far": asked == "end and keep"} if comes_back else {}
        for _again in range(2):
            await one.restart_host()
            if first == "host":
                await boot()
            await one.come_back()
            await take_in(one.service, "w1")
            if first == "worker":
                await boot()
            rows = await one.service.list_creatures()
            assert {row.name for row in rows} - {"lead"} == set(works)
            on_worker = one.engine.list_creatures()
            assert {c.name: c.is_running and not c.paused for c in on_worker} == works
            assert bool(adopted) is comes_back
            await one.leave()


async def test_who_manages_kt_is_told_that_it_waits(tmp_path, monkeypatch):
    async with _team_apart(tmp_path, monkeypatch) as (one, _http, lead, far):
        subject = Subject(
            lead.graph_id, "lead", lead.graph_id, lead.creature_id, "lead"
        )
        for change, what in ((sessions.stop, "stops"), (sessions.end, "ends")):
            if change is sessions.end:
                subject = replace(subject, session_id=far.graph_id)
            told = await change(one.service, subject, {})
            assert f"lead {what} on w1 once" in told


@pytest.mark.parametrize("order", ["remove first", "stop first"])
async def test_what_was_removed_does_not_come_back_with_the_session(
    tmp_path, monkeypatch, order
):
    async with host_and_worker(tmp_path, monkeypatch) as one, _page(one) as http:
        first = await _session(one, "first")
        kid = await _child(one.engine, "kid", first, graph=first.graph_id)
        await one.service.list_creatures(nodes={"w1"})
        await one.leave()
        at = f"/active/{first.graph_id}"
        asks = [f"{at}/creatures/{kid.creature_id}", at]
        for ask in asks if order == "remove first" else asks[::-1]:
            assert (await http.delete(ask)).json()["waiting"]
        removed = []
        remove = one.engine.remove_creature

        async def seen(creature, **how):
            removed.append(first.is_running)
            return await remove(creature, **how)

        monkeypatch.setattr(one.engine, "remove_creature", seen)
        await one.come_back()
        await wait_until(lambda: not first.is_running, timeout=10)
        await _is_done(one)
        assert removed[0] is True


async def test_a_session_that_is_removed_whole_cannot_be_stopped(tmp_path, monkeypatch):
    async with host_and_worker(tmp_path, monkeypatch) as one, _page(one) as http:
        first = await _session(one, "first")
        await one.service.list_creatures(nodes={"w1"})
        await one.leave()
        at = f"/active/{first.graph_id}"
        await http.delete(f"{at}/creatures/{first.creature_id}")
        assert (await http.delete(at)).status_code == 404


async def test_a_team_stops_although_its_away_part_is_to_be_removed(
    tmp_path, monkeypatch
):
    async with _team_apart(tmp_path, monkeypatch) as (one, http, lead, far):
        await http.delete(f"/active/{far.graph_id}/creatures/{far.creature_id}")
        stopped = await http.delete(f"/active/{lead.graph_id}")
        assert stopped.json() == {"status": "stopped", "waiting": []}
        assert not lead.is_running


async def test_a_session_nobody_stopped_goes_on_with_what_joined_it(
    tmp_path, monkeypatch
):
    async with host_and_worker(tmp_path, monkeypatch) as one, _page(one) as http:
        first, other = await _session(one, "first"), await _session(one, "other")
        await one.service.list_creatures(nodes={"w1"})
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
        await one.service.list_creatures(nodes={"w1"})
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


async def test_resuming_it_elsewhere_takes_that_back_unless_the_resume_fails(
    tmp_path, monkeypatch
):
    async with host_and_worker(tmp_path, monkeypatch) as one, _page(one) as http:
        first = await _session(one, "first")
        session_id = first.graph_id
        await one.service.list_creatures(nodes={"w1"})
        await one.leave()
        await http.delete(f"/active/{session_id}")
        before = held_before(one.service, session_id)
        resumed_on(one.service, session_id, "w2")
        assert not one.service._record.removed_creatures
        put_back(one.service, before)
        assert _shown(one)[0] == {session_id: "stop_session"}
