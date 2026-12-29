"""A computer as a node: alone, with workers at its door, and stopped."""

import asyncio
import sqlite3
from contextlib import asynccontextmanager

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory._internal.client import BlockedError
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.laboratory.delivery.shelf import HOST_SHELF
from kohakuterrarium.machines.node.host import HostNode
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.multi_node.away.deleted_channels import DeletedChannel
from kohakuterrarium.terrarium.multi_node.away.removed_creatures import RemovedCreature
from kohakuterrarium.terrarium.tools.send import GroupSendTool, SendChannelTool
from tests.helpers.machines.lab_sockets import join
from tests.helpers.waiting import wait_until

pytestmark = [pytest.mark.asyncio, pytest.mark.timeout(60)]


def _node(folder):
    return HostNode(Terrarium(session_dir=str(folder)), folder)


async def test_alone_it_leaves_no_trace_of_a_laboratory(tmp_path):
    node = _node(tmp_path / "sessions")
    tasks = asyncio.all_tasks()
    try:
        assert node.service.engine is node.engine
        assert node.service.connected_nodes() == ()
        assert not node.has_workers()
        assert await node.service.list_creatures() == ()
        assert asyncio.all_tasks() == tasks
        assert not (tmp_path / "sessions" / "mirror").exists()
        assert not (tmp_path / "sessions" / HOST_SHELF).exists()

        # Nor once its creatures run, talk on a channel and look for one that is not.
        await node.begin()
        for name in ("a", "b"):
            await node.engine.add_creature(AgentConfig(name=name), creature_id=name)
        await node.engine.connect("a", "b", channel="talk")
        a = node.engine.get_creature("a")
        context = ToolContext(
            agent_name="a",
            creature_id="a",
            session=None,
            working_dir=None,
            environment=a.agent.environment,
        )
        said = {"channel": "talk", "message": "hello"}
        assert (await SendChannelTool()._execute(said, context=context)).error is None
        for to, fails in (("b", False), ("nobody", True)):
            args = {"to": to, "message": "hello"}
            sent = await GroupSendTool()._execute(args, context=context)
            assert bool(sent.error) is fails, sent
        assert not (tmp_path / "sessions" / HOST_SHELF).exists()
    finally:
        await node.stop()


async def test_the_token_of_a_worker_says_whose_it_is(tmp_path):
    nodes = {name: _node(tmp_path / name) for name in ("ann", "ben")}

    async def host_of(token):
        return await nodes[token].open() if token in nodes else None

    door = Door(WebSocketTransport(), host_of)
    await door.open("127.0.0.1", 0)
    workers = []
    try:
        # The same machine name belongs to each account once.
        for token in ("ann", "ben"):
            workers.append(await join(door, "laptop", token))
        for node in nodes.values():
            await wait_until(lambda: node.service.connected_nodes() == ("laptop",))
        with pytest.raises(Exception, match="pass code"):
            await join(door, "laptop", "nobody")

        # Who goes away is missed by its own node only.
        await workers[0].stop()
        await wait_until(lambda: nodes["ann"].service.connected_nodes() == ())
        assert nodes["ben"].service.connected_nodes() == ("laptop",)
        assert nodes["ann"].has_workers()

        # A closed door keeps out new workers and parts from the others.
        port = door._server.local_addr[1]
        await door.close()
        assert not door.is_open
        with pytest.raises(OSError):
            await asyncio.open_connection("127.0.0.1", port)
        await wait_until(lambda: nodes["ben"].service.connected_nodes() == ())
    finally:
        for worker in workers:
            await worker.stop()
        await door.close()
        for node in nodes.values():
            await node.stop()


async def test_every_part_stops_whatever_fails(tmp_path, monkeypatch):
    node = _node(tmp_path)
    await node.open()
    stopped = []

    def fail():
        stopped.append("mirror")
        raise RuntimeError("no")

    async def fail_too():
        stopped.append("service")
        raise RuntimeError("no")

    async def stop_laboratory():
        stopped.append("laboratory")

    monkeypatch.setattr(node.mirror, "close", fail)
    monkeypatch.setattr(node.service, "shutdown", fail_too)
    monkeypatch.setattr(node.laboratory, "stop", stop_laboratory)
    await node.stop()
    await node.stop()

    assert stopped == ["mirror", "service", "laboratory"]
    assert node._membership.cancelled() or node._membership.done()
    with pytest.raises(RuntimeError, match="stopped"):
        await node.open()


async def test_a_blocked_machine_stays_out_until_it_is_unblocked(tmp_path):
    """Under another name too, and after a restart of the host."""

    @asynccontextmanager
    async def started():
        """The laboratory of a host started anew, and a door to join it at.

        As in the server, it is opened by the first that joins.
        """
        node = _node(tmp_path)

        async def host_of(_token):
            return await node.open()

        door = Door(WebSocketTransport(), host_of)
        await door.open("127.0.0.1", 0)
        try:
            yield node.laboratory, door
        finally:
            await door.close()
            await node.stop()

    async def can_join(door, name, machine=""):
        try:
            await (await join(door, name, machine=machine)).stop()
        except BlockedError:
            return False
        return True

    async with started() as (host, door):
        workers = [
            await join(door, name, machine=machine)
            for name, machine in (("a", "bad"), ("b", "bad"), ("c", "good"))
        ]
        await wait_until(lambda: host.alive_clients() == {"a", "b", "c"})
        await host.block_client("a")
        assert host.alive_clients() == {"c"}
        await host.block_client("silent")
        await host.block_client("later")
        for one in workers:
            await one.stop()

    async with started() as (host, door):
        assert host.blocked_clients() == {"a", "b", "silent", "later"}
        assert not await can_join(door, "a", "bad")
        assert not await can_join(door, "another-name", "bad")
        assert not await can_join(door, "a")
        assert not await can_join(door, "silent")
        assert await can_join(door, "a", "good")
        # A block by name alone learns the machine.
        assert not await can_join(door, "later", "late")

    async with started() as (host, door):
        assert not await can_join(door, "another-name", "late")
        host.unblock_client("a")
        host.unblock_client("later")
        assert await can_join(door, "b", "bad")
        assert await can_join(door, "later", "late")

    async with started() as (host, door):
        assert host.blocked_clients() == {"silent"}
        assert await can_join(door, "a", "bad")

    # What is said while nobody has joined yet lasts too.
    async with started() as (host, door):
        host.unblock_client("silent")
        await host.block_client("early")
    async with started() as (host, door):
        assert host.blocked_clients() == {"early"}
        assert await can_join(door, "silent")
        assert not await can_join(door, "early")


async def test_another_kt_on_the_folder_goes_on_with_the_notes_of_this_one(tmp_path):
    """Read by one that started before they were made, once its first worker comes."""
    this, other = _node(tmp_path), _node(tmp_path)

    def add(node, name):
        nobody = frozenset()
        gone = RemovedCreature(name, nobody, name, "w", "", name)
        node.record.removed_creatures.add(gone)
        node.record.deleted_channels.add(DeletedChannel(name, "talk", nobody, nobody))
        node.record.heirs.add([name], None, [name])
        node.laboratory.blocked.add(name)

    def known(node):
        record = node.record
        return (
            sorted(one.creature_id for one in record.removed_creatures.everything()),
            sorted(one.graph_id for one in record.deleted_channels.everything()),
            len(record.heirs),
            node.laboratory.blocked_clients(),
        )

    def on_disk():
        with sqlite3.connect(tmp_path / HOST_SHELF) as db:
            return db.execute("SELECT * FROM waiting ORDER BY number").fetchall()

    try:
        add(other, "before")
        add(this, "later")
        await this.stop()
        rows = on_disk()
        await other.open()
        both = ["before", "later"]
        assert known(other) == (both, both, 2, set(both))
        assert on_disk() == rows
    finally:
        await this.stop()
        await other.stop()


async def test_a_worker_is_greeted_until_it_leaves(tmp_path):
    greeted, left = [], []

    async def greet(service, name):
        assert name in service.connected_nodes()
        greeted.append(name)
        if name == "broken":
            raise RuntimeError("no")
        try:
            await asyncio.Event().wait()
        finally:
            left.append(name)

    node = HostNode(Terrarium(), tmp_path, on_join=greet)

    async def host_of(_token):
        return await node.open()

    door = Door(WebSocketTransport(), host_of)
    await door.open("127.0.0.1", 0)
    workers = {}
    try:
        for name in ("broken", "one", "two"):
            workers[name] = await join(door, name)
            await wait_until(lambda: name in greeted)
        await workers["one"].stop()
        await wait_until(lambda: left == ["one"])
        assert set(node.service.connected_nodes()) == {"broken", "two"}
    finally:
        for worker in workers.values():
            await worker.stop()
        await door.close()
        await node.stop()
    assert left == ["one", "two"]
