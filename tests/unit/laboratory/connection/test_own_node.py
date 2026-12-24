"""The node process of this computer behind the name of the host, over a socket."""

import asyncio
from contextlib import asynccontextmanager

import pytest

from kohakuterrarium.laboratory import ClientConfig, HostConfig
from kohakuterrarium.laboratory._internal.client import (
    ClientConnector,
    RequestAbortedError,
    RequestRefusedError,
    RequestTimeoutError,
    ServiceNotAvailableError,
)
from kohakuterrarium.laboratory._internal.door import Door, NodeDoor
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory._internal.transport.inproc import InProcTransport
from kohakuterrarium.laboratory._internal.transport.loopback import (
    LoopbackServer,
    LoopbackTransport,
)
from tests.helpers.waiting import wait_until


def _say(who):
    async def handler(msg):
        return {"by": who, "from": msg.sender_node, "body": msg.body}

    return handler


@asynccontextmanager
async def _laboratory(**limits):
    """A host, its node process, which never beats, and the worker ``w1``."""
    host = HostEngine(HostConfig(**limits), InProcTransport())
    host.expect_own_node(host.own_node_joined)
    await host.start(listen=False)
    transport = LoopbackTransport()

    async def found(_token):
        return host

    own_door, door = NodeDoor(transport, found), Door(transport, found)
    await own_door.open("127.0.0.1", 0)
    await door.open("127.0.0.1", 0)

    async def join(name, at, beat):
        server: LoopbackServer = at.server
        address = f"127.0.0.1:{server.port}"
        config = ClientConfig(name, address, "", heartbeat_interval_seconds=beat)
        client = ClientConnector(config, transport)
        await client.start()
        return client

    node = await join(HOST_NODE_ID, own_door, 60)
    worker = await join("w1", door, limits.get("heartbeat_interval_seconds", 5))
    try:
        yield host, node, worker
    finally:
        await worker.stop()
        await node.stop()
        await door.close()
        await own_door.close()
        await host.stop()


async def test_who_answers_for_the_name_of_the_host():
    async with _laboratory() as (host, node, worker):
        host.register_app_extension("both", _say("host"))
        host.register_app_extension("studio.identity", _say("host"))
        for client, name in ((node, "node"), (worker, "worker")):
            client.register_app_extension("both", _say(name))
            client.register_app_extension("terrarium.broadcast", _say(name))
        big = "x" * 9_000_000
        ask = {"to_node": HOST_NODE_ID, "type": "inject", "body": big}
        answer = await host.request(namespace="terrarium.broadcast", **ask)
        assert answer == {"by": "node", "from": HOST_NODE_ID, "body": big}
        ask["body"] = 1
        assert (await host.request(namespace="both", **ask))["by"] == "host"
        past = await host.request(namespace="both", past_host=True, **ask)
        assert past["by"] == "node"

        # A worker reaches the node under that name, and the host for what it serves.
        answer = await worker.request(namespace="terrarium.broadcast", **ask)
        assert answer == {"by": "node", "from": "w1", "body": 1}
        lent = await worker.request(
            to_node=HOST_NODE_ID, namespace="studio.identity", type="get_api_key"
        )
        assert lent["by"] == "host"
        # The node may ask everything, a worker what the table allows.
        for to_node, by in ((HOST_NODE_ID, "host"), ("w1", "worker")):
            answer = await node.request(to_node=to_node, namespace="both", type="x")
            assert answer == {"by": by, "from": HOST_NODE_ID, "body": None}
        with pytest.raises(RequestRefusedError):
            await worker.request(to_node=HOST_NODE_ID, namespace="both", type="x")
        with pytest.raises(ServiceNotAvailableError):
            await node.request(to_node=HOST_NODE_ID, namespace="nobody", type="x")


async def test_the_node_is_never_too_late():
    limits = {"heartbeat_timeout_seconds": 0.4, "heartbeat_interval_seconds": 60}
    async with _laboratory(**limits) as (host, node, _worker):
        node.register_app_extension("terrarium.broadcast", _say("node"))
        # The worker is as silent as the node.
        await wait_until(lambda: "w1" not in host.alive_clients(), timeout=10)
        assert host.has_own_node
        ask = {"to_node": HOST_NODE_ID, "namespace": "terrarium.broadcast"}
        assert (await host.request(type="inject", **ask))["by"] == "node"


async def test_the_node_is_no_member_and_is_waited_for():
    async with _laboratory() as (host, node, worker):
        assert host.alive_clients() == {"w1"} and host.has_own_node

        async def forever(_msg):
            await asyncio.sleep(60)

        node.register_app_extension("slow", forever)
        waiting = asyncio.create_task(
            host.request(to_node=HOST_NODE_ID, namespace="slow", type="x")
        )
        await asyncio.sleep(0.05)
        await node.stop()
        with pytest.raises(RequestAbortedError):
            await waiting
        await wait_until(lambda: not host.has_own_node)
        ask = {"to_node": HOST_NODE_ID, "namespace": "terrarium.broadcast"}
        # A process that comes back is waited for, as long as the caller likes.
        with pytest.raises(RequestTimeoutError):
            await host.request(type="inject", timeout=0.05, **ask)
        with pytest.raises(RequestAbortedError):
            await worker.request(type="inject", **ask)


async def test_a_node_that_closes_gets_no_new_request():
    async with _laboratory() as (host, node, _worker):
        node.register_app_extension("terrarium.broadcast", _say("node"))
        next_one, closes = asyncio.Event(), True
        host.expect_own_node(next_one.wait, lambda: closes)
        ask = {"to_node": HOST_NODE_ID, "namespace": "terrarium.broadcast"}
        asking = asyncio.create_task(host.request(type="inject", **ask))
        await asyncio.sleep(0.1)
        assert not asking.done()
        closes = False
        next_one.set()
        assert (await asyncio.wait_for(asking, 5))["by"] == "node"
