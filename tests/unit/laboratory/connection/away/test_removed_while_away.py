"""Creatures and channels removed, or creatures stopped, while their machine is away."""

import asyncio
import json
import time
from contextlib import asynccontextmanager
from dataclasses import replace

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2 import active
from kohakuterrarium.api.routes.sessions_v2.creatures import ctl
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.multi_node import late as late_machines
from kohakuterrarium.terrarium.multi_node.group.changes import (
    ClusterChanges,
    MachineLostError,
)
from kohakuterrarium.terrarium.tools.channel import GroupChannelTool
from kohakuterrarium.terrarium.tools.context import machine_links
from kohakuterrarium.terrarium.tools.lifecycle import (
    GroupControlNodeTool,
    GroupRemoveNodeTool,
)
from kohakuterrarium.terrarium.tools.send import GroupSendTool
from kohakuterrarium.terrarium.tools.status import GroupStatusTool
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.machines.two_workers import team_of_two, two_workers
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


def context_of(creature):
    return ToolContext(
        agent_name=creature.name,
        creature_id=creature.creature_id,
        session=None,
        working_dir=None,
        environment=creature.agent.environment,
    )


async def use(creature, tool, **args):
    result = await tool._execute(args, context=context_of(creature))
    assert result.error is None, result.error
    return result.output


async def _child(engine, name, parent, **where):
    return await engine.add_creature(
        AgentConfig(name=name), parent_creature_id=parent.creature_id, **where
    )


async def _saved(one, name):
    """A creature of the worker, in a session that the server lists."""
    session = await lifecycle.start_creature(
        one.service, config=AgentConfig(name=name), on_node="w1"
    )
    return one.engine.get_creature(session.creatures[0]["creature_id"])


async def _team(service, engines):
    """``b`` on w2 has the child ``a`` on w1, and that one ``c`` beside it."""
    a, b = await team_of_two(service, engines)
    a.is_privileged = False
    a.parent_creature_id = b.creature_id
    c = await _child(engines["w1"], "c", a, graph=a.graph_id)
    await service.list_creatures(nodes={"w1"})
    await service.group.kin.settled()
    return a, b, c


@pytest.mark.parametrize("subtree", [False, True])
async def test_a_creature_goes_when_its_machine_is_back(subtree):
    async with two_workers() as (service, engines, _w1, _w2):
        a, b, c = await _team(service, engines)
        w1 = engines["w1"]
        await service.leave()
        done = json.loads(
            await use(b, GroupRemoveNodeTool(), creature_id="a", subtree=subtree)
        )
        named = "c, a" if subtree else "a"
        assert done["later"] == (
            f"Still to be removed: {named} on 'w1', as soon as that machine is back."
        )
        assert a.is_running and a.creature_id in w1
        # For the team it is gone at once.
        listed = await use(b, GroupStatusTool())
        assert a.creature_id not in listed
        assert (c.creature_id in listed) is not subtree

        # Nothing waits for it: whoever writes to it is told so.
        sent = await GroupSendTool()._execute(
            {"to": "a", "message": "hello"}, context=context_of(b)
        )
        assert sent.error and "held_for" not in str(sent.output)

        # What it starts meanwhile is below it too.
        late = await _child(w1, "late", a, graph=a.graph_id)
        await service.come_back()
        await service.list_creatures()
        await wait_until(lambda: a.creature_id not in w1, timeout=10)
        await wait_until(lambda: not service._record.removed_creatures, timeout=10)
        await service.group.kin.settled()
        for below in (c, late):
            assert (below.creature_id in w1) is not subtree
        if subtree:
            assert not service._cluster_links and not service._cross_subs
            assert machine_links(engines["w2"], b.graph_id) == {}
        else:
            assert c.parent_creature_id == late.parent_creature_id == b.creature_id
        assert b.is_running


async def test_one_the_user_made_privileged_meanwhile_stays():
    async with two_workers() as (service, engines, _w1, _w2):
        a, b, _c = await _team(service, engines)
        await service.leave()
        await use(b, GroupRemoveNodeTool(), creature_id="a")
        a.is_privileged = True
        await service.come_back()
        await service.list_creatures()
        await wait_until(lambda: not service._record.removed_creatures, timeout=10)
        assert a.creature_id in engines["w1"] and a.is_running


async def test_one_made_privileged_below_a_removed_one_stays_too():
    async with two_workers() as (service, engines, _w1, _w2):
        a, b, c = await _team(service, engines)
        beside = await _child(engines["w1"], "beside", a, graph=a.graph_id)
        await service.list_creatures(nodes={"w1"})
        await service.leave()
        await use(b, GroupRemoveNodeTool(), creature_id="a", subtree=True)
        c.is_privileged = True
        await service.come_back()
        await service.list_creatures()
        await wait_until(lambda: not service._record.removed_creatures, timeout=10)
        assert c.creature_id in engines["w1"] and c.is_running
        assert a.creature_id not in engines["w1"]
        assert beside.creature_id not in engines["w1"]


async def test_a_machine_lost_in_the_middle_deletes_the_channel_later(monkeypatch):
    async with two_workers() as (service, engines, _w1, _w2):
        a, b, _c = await _team(service, engines)
        ask = ClusterChanges._ask

        async def lost(self, part, verb, **args):
            if part["machine"] == "w1" and verb == "delete_channel":
                raise MachineLostError("'w1' was lost")
            return await ask(self, part, verb, **args)

        monkeypatch.setattr(ClusterChanges, "_ask", lost)
        done = await use(b, GroupChannelTool(), action="delete", channel="news")
        monkeypatch.undo()
        assert "Still to be deleted on 'w1'" in done
        await service.list_creatures()
        await wait_until(lambda: "news" not in a.listen_channels, timeout=10)


async def test_a_channel_is_deleted_when_its_machine_is_back():
    async with two_workers() as (service, engines, _w1, _w2):
        a, b, _c = await _team(service, engines)
        await service.leave()
        args = {"action": "delete", "channel": "news"}
        done = json.loads(await use(b, GroupChannelTool(), **args))
        assert done["later"] == (
            "Still to be deleted on 'w1', as soon as that machine is back."
        )
        assert "news" not in engines["w2"].get_graph(b.graph_id).channels
        assert "news" in a.listen_channels
        await service.come_back()
        await service.list_creatures()
        await wait_until(lambda: "news" not in a.listen_channels, timeout=10)
        await wait_until(lambda: not service._record.deleted_channels, timeout=10)


async def control(creature, action, *, ident="a"):
    args = {"creature_id": ident, "action": action}
    return await GroupControlNodeTool()._execute(args, context=context_of(creature))


async def use_control(creature, action):
    return await use(creature, GroupControlNodeTool(), creature_id="a", action=action)


@pytest.mark.parametrize(
    ("actions", "done"),
    [
        (["stop"], "stopped"),
        (["kill"], "killed"),
        (["pause"], "paused"),
        # What was asked last counts.
        (["pause", "stop"], "stopped"),
    ],
)
async def test_a_creature_is_held_back_when_its_machine_is_back(actions, done):
    async with two_workers() as (service, engines, _w1, _w2):
        a, b, c = await _team(service, engines)
        await service.leave()
        # What needs the machine says which one is away.
        for action in ("start", "resume"):
            refused = await control(b, action)
            assert refused.error.startswith("machine 'w1' is away since")
            assert "Nothing was changed" in refused.error
        for action in actions:
            answer = await control(b, action)
        assert json.loads(answer.output) == {
            done: a.creature_id,
            "later": f"Still to be {done}: a on 'w1', as soon as that machine is back.",
        }
        assert a.is_running and not a.paused

        # For the team it is so at once.
        listed = await use(b, GroupStatusTool())
        (line,) = [one for one in listed.splitlines() if one.startswith("- a")]
        shown = {"stopped": ": stopped,", "killed": ": stopped, killed,"}
        assert shown.get(done, ": away, paused,") in line
        again = await control(b, actions[-1])
        state = "already paused" if done == "paused" else "not running"
        assert state in again.error
        sent = await GroupSendTool()._execute(
            {"to": "a", "message": "hello"}, context=context_of(b)
        )
        assert bool(sent.error) is (done != "paused")

        await service.come_back()
        await service.list_creatures()
        await wait_until(lambda: not service._record.removed_creatures, timeout=10)
        assert (a.is_running, a.paused) == (done == "paused", done == "paused")
        assert a.killed is (done == "killed")
        assert c.is_running and a.creature_id in engines["w1"]
        # It is no lasting order: it runs again when it is told to.
        freed = await control(b, "resume" if done == "paused" else "start")
        assert freed.error is None, freed.error
        await service.list_creatures()
        await service.group.kin.settled()
        assert a.is_running and not a.paused


@pytest.mark.parametrize(
    ("hold", "back"), [("stop", "start"), ("kill", "start"), ("pause", "resume")]
)
async def test_what_only_waits_is_taken_back(hold, back):
    async with two_workers() as (service, engines, _w1, _w2):
        a, b, _c = await _team(service, engines)
        await service.leave()
        assert (await control(b, hold)).error is None
        taken = json.loads(await use_control(b, back))
        assert taken["taken_back"] == hold and "had not done it" in taken["note"]
        again = await control(b, back)
        assert "Nothing was changed" in again.error
        await service.come_back()
        await service.list_creatures()
        await service.group.kin.settled()
        assert a.is_running and not a.paused and not a.killed


async def test_one_made_privileged_meanwhile_is_not_stopped():
    async with two_workers() as (service, engines, _w1, _w2):
        a, b, _c = await _team(service, engines)
        await service.leave()
        assert (await control(b, "stop")).error is None
        a.is_privileged = True
        await service.come_back()
        await service.list_creatures()
        await wait_until(lambda: not service._record.removed_creatures, timeout=10)
        assert a.is_running


async def test_one_that_was_removed_after_it_was_stopped_is_gone():
    async with two_workers() as (service, engines, _w1, _w2):
        a, b, _c = await _team(service, engines)
        await service.leave()
        assert (await control(b, "stop")).error is None
        await use(b, GroupRemoveNodeTool(), creature_id="a")
        await service.come_back()
        await service.list_creatures()
        await wait_until(lambda: a.creature_id not in engines["w1"], timeout=10)


async def test_a_machine_lost_in_the_middle_stops_it_later(monkeypatch):
    async with two_workers() as (service, engines, _w1, _w2):
        a, b, _c = await _team(service, engines)

        async def lost(self, part, verb, **args):
            raise MachineLostError("'w1' was lost")

        monkeypatch.setattr(ClusterChanges, "_ask", lost)
        assert (await control(b, "start")).error
        done = json.loads((await control(b, "stop")).output)
        monkeypatch.undo()
        assert done["later"].startswith("Still to be stopped: a on 'w1'")
        await service.list_creatures()
        await wait_until(lambda: not a.is_running, timeout=10)


@asynccontextmanager
async def _stops_slowly(creature):
    """The creature begins to stop, and has stopped only once ``go_on`` is set."""
    begun, go_on, stop = asyncio.Event(), asyncio.Event(), creature.stop

    async def slowly():
        begun.set()
        await go_on.wait()
        await stop()

    creature.stop = slowly
    try:
        yield begun, go_on
    finally:
        go_on.set()
        del creature.stop


@pytest.mark.parametrize("how", ["tool", "page"])
@pytest.mark.parametrize("slow", ["c", "a"], ids=["before its turn", "under way"])
async def test_what_a_creature_is_told_since_counts_and_not_its_note(slow, how):
    async with two_workers() as (service, engines, _w1, _w2):
        a, b, c = await _team(service, engines)
        await service.leave()
        for one in ("c", "a"):
            assert (await control(b, "stop", ident=one)).error is None
        notes = service._record.removed_creatures

        async def start():
            if how == "page":
                return await service.start_creature(a.creature_id)
            await control(b, "start")

        async with _stops_slowly({"a": a, "c": c}[slow]) as (begun, go_on):
            await service.come_back()
            await service.list_creatures()
            await asyncio.wait_for(begun.wait(), 10)
            told = asyncio.create_task(start())
            # It is told now, or waits for the stop that is under way.
            await wait_until(
                lambda: told.done()
                or all(note.name != "a" for note in notes.everything()),
                timeout=10,
            )
            go_on.set()
            await told
        await service.group.kin.settled()
        assert a.is_running and not c.is_running
        assert not notes


async def test_a_note_holds_when_what_was_told_since_did_not_arrive(monkeypatch):
    async with two_workers() as (service, engines, _w1, _w2):
        a, b, c = await _team(service, engines)
        await service.leave()
        for one in ("c", "a"):
            assert (await control(b, "stop", ident=one)).error is None

        async def lost(self, part, verb, **args):
            raise MachineLostError("'w1' was lost")

        async with _stops_slowly(c) as (begun, _go_on):
            await service.come_back()
            await service.list_creatures()
            await asyncio.wait_for(begun.wait(), 10)
            monkeypatch.setattr(ClusterChanges, "_ask", lost)
            assert "was lost" in (await control(b, "start")).error
            monkeypatch.undo()
        await wait_until(lambda: not a.is_running, timeout=10)


async def test_a_session_that_runs_anew_is_not_stopped():
    async with two_workers() as (service, engines, _w1, _w2):
        a, b, _c = await _team(service, engines)
        await service.leave()
        assert (await control(b, "stop")).error is None
        notes = service._record.removed_creatures
        (note,) = notes.everything()
        # As if another process of the machine had run it then.
        notes.add(replace(note, process="an earlier one"))
        await service.come_back()
        await service.list_creatures()
        await wait_until(lambda: not notes, timeout=10)
        assert a.is_running


@pytest.mark.parametrize("restart", [False, True], ids=["same host", "next host"])
async def test_the_session_page_stops_and_removes_on_a_machine_that_is_away(
    tmp_path, monkeypatch, restart
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        first = await _saved(one, "first")
        kid = await _child(one.engine, "kid", first, graph=first.graph_id)
        gone = await _child(one.engine, "gone", first, graph=first.graph_id)
        await one.service.list_creatures(nodes={"_host", "w1"})
        await one.leave()
        async with _page(one.service) as http:
            at = f"/sessions/{first.graph_id}/creatures/kid"
            started = await http.post(f"{at}/start")
            assert "machine 'w1' is not connected" in started.text
            for _twice in range(2):
                stopped = await http.post(f"{at}/stop")
                assert stopped.status_code == 200, stopped.text
                assert stopped.json()["waiting"] == [{"name": "kid", "machine": "w1"}]
            removed = await http.delete(
                f"/active/{first.graph_id}/creatures/{gone.creature_id}"
            )
            assert removed.status_code == 200, removed.text
            assert removed.json()["waiting"] == [{"name": "gone", "machine": "w1"}]
        assert kid.is_running and gone.creature_id in one.engine
        if restart:
            await one.restart_host()
        await one.come_back()
        await wait_until(lambda: not kid.is_running, timeout=10)
        await wait_until(lambda: gone.creature_id not in one.engine, timeout=10)
        await wait_until(lambda: not one.service._record.removed_creatures, timeout=10)
        assert first.is_running


@pytest.mark.parametrize("restart", [False, True], ids=["same host", "next host"])
async def test_the_session_page_removes_what_is_below_on_a_machine_that_is_away(
    tmp_path, monkeypatch, restart
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        lead = await one.service.add_creature(
            AgentConfig(name="lead"), is_privileged=True
        )
        middle = await _child(one.node.engine, "middle", lead, graph=lead.graph_id)
        last = await _child(one.engine, "last", middle)
        direct = await _child(one.engine, "direct", lead)
        await one.service.list_creatures(nodes={"_host", "w1"})
        await one.service.group.kin.settled()
        await one.leave()
        waiting = await lifecycle.remove_creature(
            one.service, lead.graph_id, direct.creature_id
        )
        assert waiting == [{"name": "direct", "machine": "w1"}]
        waiting = await lifecycle.remove_creature(
            one.service, lead.graph_id, middle.creature_id, subtree=True
        )
        assert waiting == [{"name": "last", "machine": "w1"}]
        assert middle.creature_id not in one.node.engine
        assert last.creature_id in one.engine
        if restart:
            await one.restart_host()
        await one.come_back()
        await wait_until(lambda: last.creature_id not in one.engine, timeout=10)
        await wait_until(lambda: direct.creature_id not in one.engine, timeout=10)
        notes = one.service._record.removed_creatures
        await wait_until(lambda: not notes, timeout=10)


@asynccontextmanager
async def _page(service):
    app = FastAPI()
    app.dependency_overrides[get_service] = lambda: service
    app.include_router(ctl.router, prefix="/sessions")
    app.include_router(active.router, prefix="/active")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
        yield http


async def test_the_page_shows_and_changes_creatures_whose_machine_is_away(
    tmp_path, monkeypatch
):
    async with (
        host_and_worker(tmp_path, monkeypatch) as one,
        _page(one.service) as http,
    ):
        lead = await one.service.add_creature(
            AgentConfig(name="lead"), is_privileged=True
        )
        far = await _child(one.engine, "far", lead)
        alone = await _saved(one, "alone")
        await one.service.list_creatures(nodes={"_host", "w1"})
        await one.service.group.kin.settled()
        before = time.time()
        await one.leave()

        async def shown(session_id):
            session = await http.get(f"/active/{session_id}")
            listed = await http.get(f"/active/{session_id}/creatures")
            assert session.json()["creatures"] == listed.json()
            graphs = (await one.service.runtime_graph_snapshot())["graphs"]
            (graph,) = [
                g
                for g in graphs
                if session_id in {m["graph_id"] for m in g.get("members", [g])}
            ]
            rows = {row["name"]: row for row in graph["creatures"]}
            assert rows.keys() == {row["name"] for row in listed.json()}
            for row in listed.json():
                for key in ("away_since", "held"):
                    assert row.get(key) == rows[row["name"]].get(key)
            return session.json()["session_id"], rows

        # The team goes on under its own id, asked for by either.
        for session_id in (lead.graph_id, far.graph_id):
            found, rows = await shown(session_id)
            assert found == min(lead.graph_id, far.graph_id)
            assert "away_since" not in rows["lead"]
            assert rows["far"]["home_node"] == "w1" and rows["far"]["held"] == ""
            assert rows["far"]["parent_creature_id"] == lead.creature_id
            assert before - 1 <= rows["far"]["away_since"] <= time.time()
        (listing,) = (await http.get("/active")).json()
        assert listing["creatures"] == 2
        graphs = (await one.service.runtime_graph_snapshot())["graphs"]
        (graph,) = [g for g in graphs if g["graph_id"] == alone.graph_id]
        assert graph["away_since"] and graph["creatures"][0]["name"] == "alone"

        at = f"/sessions/{lead.graph_id}/creatures/far"
        assert (await http.post(f"{at}/start")).status_code == 404
        assert (await http.post(f"{at}/stop")).json()["waiting"]
        assert (await shown(lead.graph_id))[1]["far"]["held"] == "stop"
        (away,) = one.service._record.absent_workers()
        assert away["creatures"] == {far.creature_id: "stop", alone.creature_id: ""}
        assert (await http.post(f"{at}/start")).status_code == 200
        assert (await shown(lead.graph_id))[1]["far"]["held"] == ""

        for ident in (far, alone):
            gone = await http.delete(
                f"/active/{ident.graph_id}/creatures/{ident.creature_id}"
            )
            assert gone.json()["waiting"], gone.text
        assert (await shown(lead.graph_id))[1].keys() == {"lead"}
        assert (await http.get(f"/active/{alone.graph_id}")).status_code == 404
        (away,) = one.service._record.absent_workers()
        assert away["sessions"] == []
        assert away["removed"] == sorted({far.graph_id, alone.graph_id})
        assert away["creatures"] == {}

        await one.come_back()
        await wait_until(lambda: not one.engine.list_creatures(), timeout=10)


@pytest.mark.parametrize("is_late", [False, True], ids=["in time", "late"])
async def test_a_machine_that_only_does_not_answer_removes_it_later(
    monkeypatch, is_late
):
    """Fault: a machine that answers slowly is taken to have removed it already."""
    if is_late:
        for patience in ("SOON_SECONDS", "AGAIN_SECONDS"):
            monkeypatch.setattr(late_machines, patience, 0)
    async with two_workers() as (service, engines, _w1, _w2):
        a, b, _c = await _team(service, engines)
        changes = "kohakuterrarium.terrarium.multi_node.group.changes"
        with monkeypatch.context() as silent:
            silent.setattr(
                f"{changes}.absence", lambda part: part["machine"] == "w1" and "silent"
            )
            done = await use(b, GroupRemoveNodeTool(), creature_id="a")
        assert "a on 'w1'" in done
        await service.list_creatures()
        await wait_until(lambda: a.creature_id not in engines["w1"], timeout=10)
        await wait_until(lambda: not service._record.removed_creatures, timeout=10)
