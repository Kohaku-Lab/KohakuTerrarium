"""A host with two workers on real links, one of which can go away and come back."""

from contextlib import asynccontextmanager
from functools import partial

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.machines.answers import (
    StudioDeployAdapter,
    TerrariumBroadcastAdapter,
    TerrariumGroupAdapter,
    TerrariumGroupHostAdapter,
    TerrariumNodeAdapter,
    TerrariumOutputWireAdapter,
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.studio.node import operations
from kohakuterrarium.studio.sessions.rejoined import learn_sessions
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.multi_node.routing import (
    is_starting,
    machines_missed,
    may_return,
)
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from tests.helpers.machines.lab_sockets import Wire, join, laboratory
from tests.helpers.waiting import wait_until


@asynccontextmanager
async def two_workers(beat: float = 5.0):
    """A service with an engine on ``w1``, whose line can be cut, and on ``w2``."""
    async with laboratory("w2", beat=beat) as (host, w2), Wire(host) as wire:
        w1 = await join(host, "w1", over=wire)
        operations.load()
        here, service, adapters = _on_the_host(host)
        engines, links = {}, []
        for node in (w1, w2):
            engine = engines[node.client_id] = Terrarium()
            TerrariumRuntimeAdapter(engine, node)
            TerrariumBroadcastAdapter(engine, node)
            TerrariumOutputWireAdapter(engine, node)
            TerrariumNodeAdapter(engine, node)
            TerrariumGroupAdapter(engine, node)
            StudioDeployAdapter(engine, node)
            service.add_remote(node.client_id)

        async def leave():
            links.append((w1.link, host._clients.get("w1")))
            wire.cut_at_worker()
            service.drop_remote("w1")

        async def come_back():
            wire.repair()
            link, known = links[-1]
            await wait_until(lambda: w1.link not in (0, link), timeout=10)
            # The host has it a moment after the worker knows that it is connected.
            await wait_until(
                lambda: host._clients.get("w1") not in (None, known), timeout=10
            )
            service.add_remote("w1")

        async def restart_host():
            """The service of a host that knows nothing but what its workers tell."""
            nonlocal here, service, adapters
            connected = service.connected_nodes()
            for one in adapters:
                one.detach()
            host.unregister_app_extension("terrarium.stream")
            await service.shutdown()
            here, service, adapters = _on_the_host(host)
            equip()
            for name in connected:
                service.add_remote(name)
                await learn_sessions(service, name)
            return service

        def equip():
            service.leave, service.come_back, service.w2 = leave, come_back, w2
            service.restart_host, service.wire = restart_host, wire

        equip()
        try:
            yield service, engines, w1, w2
        finally:
            await w1.stop()
            for engine in (*engines.values(), here):
                await engine.shutdown()


async def know_all(service):
    """Have the host know what every machine runs now, however late that answers.

    ``list_creatures()`` alone gives what is shown: of a late machine what was known.
    """
    await service.list_creatures(nodes=set(service._remotes))
    await service.group.kin.settled()


def _on_the_host(host):
    """The engine of the host, its service, and what answers the workers."""
    here = Terrarium()
    service = MultiNodeTerrariumService(host=host, engine=here)
    relay = TerrariumOutputWireAdapter(here, host)
    relay.set_names(service.names)
    relay.set_cluster_members(lambda one: service._record.team_of(service, one))
    relay.set_away_at(service._record.away_at)
    relay.set_may_return(partial(may_return, service))
    relay.set_missed(lambda one: machines_missed(service, one))
    relay.set_is_starting(lambda one: is_starting(service, one))
    adapters = [
        TerrariumBroadcastAdapter(here, host),
        relay,
        TerrariumGroupHostAdapter(service.group, host),
        TerrariumGroupAdapter(here, host),
    ]
    return here, service, adapters


async def team_of_two(service, engines):
    """``a`` on ``w1`` hears ``b`` on ``w2`` on the channel news."""
    a = await service.add_creature(AgentConfig(name="a"), on_node="w1")
    b = await service.add_creature(AgentConfig(name="b"), on_node="w2")
    await service.connect(b.creature_id, a.creature_id, channel="news")
    return engines["w1"].get_creature(a.creature_id), engines["w2"].get_creature(
        b.creature_id
    )


def read_by(creature):
    """All that the creature's model was given."""
    return str(creature.agent.controller.conversation.to_messages())
