"""Creatures and channels removed while the machine that has them is away."""

import json

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.multi_node.group.changes import (
    ClusterChanges,
    MachineLostError,
)
from kohakuterrarium.terrarium.tools.channel import GroupChannelTool
from kohakuterrarium.terrarium.tools.context import machine_links
from kohakuterrarium.terrarium.tools.lifecycle import GroupRemoveNodeTool
from kohakuterrarium.terrarium.tools.send import GroupSendTool
from kohakuterrarium.terrarium.tools.status import GroupStatusTool
from tests.helpers.host_and_worker import host_and_worker
from tests.helpers.two_workers import team_of_two, two_workers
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


async def _team(service, engines):
    """``b`` on w2 has the child ``a`` on w1, and that one ``c`` beside it."""
    a, b = await team_of_two(service, engines)
    a.is_privileged = False
    a.parent_creature_id = b.creature_id
    c = await _child(engines["w1"], "c", a, graph=a.graph_id)
    await service.list_creatures()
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
        await service.list_creatures()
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
        await one.service.list_creatures()
        await one.service.group.kin.settled()
        await one.leave()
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
        notes = one.service._record.removed_creatures
        await wait_until(lambda: not notes, timeout=10)


async def test_a_machine_that_only_does_not_answer_removes_it_later(monkeypatch):
    async with two_workers() as (service, engines, _w1, _w2):
        a, b, _c = await _team(service, engines)
        changes = "kohakuterrarium.terrarium.multi_node.group.changes"
        monkeypatch.setattr(
            f"{changes}.absence", lambda part: part["machine"] == "w1" and "silent"
        )
        done = await use(b, GroupRemoveNodeTool(), creature_id="a")
        monkeypatch.undo()
        assert "a on 'w1'" in done
        await service.list_creatures()
        await wait_until(lambda: a.creature_id not in engines["w1"], timeout=10)
        await wait_until(lambda: not service._record.removed_creatures, timeout=10)
