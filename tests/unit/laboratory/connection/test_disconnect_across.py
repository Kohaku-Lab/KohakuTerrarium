"""A creature is parted from a team: no machine tells the next host of it."""

import asyncio

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.machines.answers import TerrariumBroadcastAdapter
from kohakuterrarium.terrarium.multi_node.bridges import Bridge, hear_again
from kohakuterrarium.terrarium.multi_node.channels.hearing import stop_hearing
from kohakuterrarium.terrarium.multi_node.channels.replication import (
    forget_graphs,
    subscribe,
)
from kohakuterrarium.terrarium.multi_node.record import (
    held_before,
    put_back,
    record_of,
)
from tests.helpers.machines.two_workers import read_by, two_workers
from tests.helpers.waiting import wait_until
from tests.unit.laboratory.connection.group.test_group_changes_across import say

pytestmark = pytest.mark.timeout(60)

# For everyone, so that whoever still hears it reads it at once.
AFTER_IT = "@all after it"


async def _told(service):
    """The sessions that each machine says it shares a channel with."""
    rows = [
        row
        for node in ("w1", "w2")
        for row in await service.node_call("sessions.bridges", node=node)
    ]
    return {row[key] for row in rows for key in ("graph_id", "peer_graph_id")}


async def _team(service, *names):
    """tom on one machine and the others on the second hear each other on ``plan``."""
    made = [
        await service.add_creature(AgentConfig(name=name), on_node=node)
        for name, node in (("tom", "w1"), *((name, "w2") for name in names))
    ]
    for one in made[1:]:
        await service.connect(made[0].creature_id, one.creature_id, channel="plan")
    # A host that starts has both sides hear each other.
    return await service.restart_host(), *made


async def test_neither_machine_hears_the_other_after_a_disconnect():
    async with two_workers() as (service, _engines, _w1, _w2):
        service, tom, lea, out = await _team(service, "lea", "out")
        assert await _told(service) == {tom.graph_id, lea.graph_id, out.graph_id}
        ends = tom.creature_id, lea.creature_id
        await service.connect(*ends, channel="more")
        await service.disconnect(*ends, channel="plan")
        team = {tom.graph_id, lea.graph_id, out.graph_id}
        assert record_of(service).team_of(service, tom.graph_id) == team
        await service.disconnect(*ends, channel="more")
        assert await _told(service) == {tom.graph_id, out.graph_id}
        assert record_of(service).team_of(service, lea.graph_id) == {lea.graph_id}


async def test_the_other_way_goes_on_after_a_disconnect():
    async with two_workers() as (service, _engines, _w1, _w2):
        service, tom, lea = await _team(service, "lea")
        await service.connect(lea.creature_id, tom.creature_id, channel="plan")
        await service.disconnect(tom.creature_id, lea.creature_id, channel="plan")
        team = {tom.graph_id, lea.graph_id}
        assert record_of(service).team_of(service, tom.graph_id) == team
        assert await _told(service) == team


@pytest.mark.parametrize(
    "parted, stays, away",
    [
        ("w1", "w2", False),
        ("w2", "w1", False),
        ("w2", "w2", False),
        ("w1", "w1", False),
        ("w2", "w1", True),
    ],
)
async def test_the_other_listeners_go_on_hearing_the_channel(parted, stays, away):
    """tom loses one of his two listeners, also while the other's machine is away."""
    async with two_workers() as (service, engines, _w1, _w2):
        at = "w2" if away else "w1"
        made = {}
        for name, node in (("tom", at), ("lea", parted), ("out", stays)):
            info = await service.add_creature(AgentConfig(name=name), on_node=node)
            made[name] = engines[node].get_creature(info.creature_id)
        tom, lea, out = made.values()
        for one in (lea, out):
            await service.connect(tom.creature_id, one.creature_id, channel="plan")
        if away:
            await service.leave()
        await service.disconnect(tom.creature_id, lea.creature_id, channel="plan")
        await say(tom, "plan", AFTER_IT)
        if away:
            await service.come_back()
        await wait_until(lambda: "after it" in read_by(out), timeout=10)
        assert "after it" not in read_by(lea)

        await service.disconnect(tom.creature_id, out.creature_id, channel="plan")
        info = await service.get_creature_info(tom.creature_id)
        assert info.send_channels == ()


@pytest.mark.parametrize("how", ["disconnect", "one line"])
async def test_who_has_no_line_left_goes_on_alone(how):
    """lea and out are one graph on their machine, only by the channel tom sends on."""
    async with two_workers() as (service, engines, _w1, _w2):
        tom, lea, out = [
            await service.add_creature(AgentConfig(name=name), on_node=node)
            for name, node in (("tom", "w1"), ("lea", "w2"), ("out", "w2"))
        ]
        for sender, one in ((out, lea), (tom, lea), (tom, out)):
            await service.connect(sender.creature_id, one.creature_id, channel="plan")
        service = await service.restart_host()
        if how == "disconnect":
            for sender in (tom, out):
                await service.disconnect(
                    sender.creature_id, lea.creature_id, channel="plan"
                )
        else:
            # The graph that the page knows the whole team by.
            await service.wire_creature(
                tom.graph_id, lea.creature_id, "plan", "listen", enabled=False
            )
        tom, lea, out = [
            engines[node].get_creature(one.creature_id)
            for node, one in (("w1", tom), ("w2", lea), ("w2", out))
        ]
        assert lea.graph_id != out.graph_id
        team = {tom.graph_id, out.graph_id}
        assert record_of(service).team_of(service, tom.graph_id) == team
        assert record_of(service).team_of(service, lea.graph_id) == {lea.graph_id}
        assert await _told(service) == team
        # The only listener that is left reads at once what names nobody.
        await say(tom, "plan", "after it")
        await wait_until(lambda: "after it" in read_by(out), timeout=10)
        assert "after it" not in read_by(lea)


@pytest.mark.parametrize("while_it", ["is heard again", "another is heard again"])
async def test_a_disconnect_while_channels_are_passed_on_again(while_it, monkeypatch):
    async with two_workers() as (service, _engines, _w1, _w2):
        service, tom, lea, out = await _team(service, "lea", "out")
        passes_on, parted = TerrariumBroadcastAdapter.proxy_subscribe, []

        async def pass_on(self, **kwargs):
            is_lea = kwargs["target_graph_id"] == lea.graph_id
            if not parted and is_lea == (while_it == "is heard again"):
                parted.append(lea)
                ends = tom.creature_id, lea.creature_id
                await service.disconnect(*ends, channel="plan")
            return await passes_on(self, **kwargs)

        monkeypatch.setattr(TerrariumBroadcastAdapter, "proxy_subscribe", pass_on)
        for one in (lea, out):
            bridge = Bridge(("w2", one.graph_id), ("w1", tom.graph_id), "plan")
            record_of(service).unheard.add(bridge)
        await hear_again(service)
        assert parted
        assert await _told(service) == {tom.graph_id, out.graph_id}


@pytest.mark.parametrize("meanwhile", ["a resume is undone", "it is subscribed to"])
async def test_a_channel_that_is_passed_on_again_stays_heard(meanwhile, monkeypatch):
    async with two_workers() as (service, engines, _w1, _w2):
        service, tom, lea = await _team(service, "lea")
        bridge = Bridge(("w2", lea.graph_id), ("w1", tom.graph_id), "plan")
        record_of(service).unheard.add(bridge)
        if meanwhile == "a resume is undone":
            before = held_before(service, lea.graph_id)
            forget_graphs(service, [lea.graph_id])
            put_back(service, before)
            await hear_again(service)
        else:
            passes_on = TerrariumBroadcastAdapter.proxy_subscribe
            asked, passed = asyncio.Event(), asyncio.Event()

            async def pass_on(self, **kwargs):
                is_first = not asked.is_set()
                await passes_on(self, **kwargs)
                asked.set()
                if is_first:
                    await passed.wait()

            monkeypatch.setattr(TerrariumBroadcastAdapter, "proxy_subscribe", pass_on)
            stop_hearing(service, bridge.subscription, lea.graph_id)
            ends = bridge.hearer, bridge.sender
            other = asyncio.create_task(subscribe(service, *ends, bridge.channel))
            await asked.wait()
            await hear_again(service)
            passed.set()
            assert await other == ""
        speaker = engines["w1"].get_creature(tom.creature_id)
        listener = engines["w2"].get_creature(lea.creature_id)
        await say(speaker, "plan", "are you there")
        await wait_until(lambda: "are you there" in read_by(listener), timeout=10)
