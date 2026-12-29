"""Who gets in with a key of its own: what stands between a lost laptop, or a stranger at
an address that KT had once, and the creatures."""

import asyncio
from contextlib import suppress
from dataclasses import replace
from types import SimpleNamespace

import pytest

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import shared_node, stop_shared
from kohakuterrarium.api.machines.paired import paired as paired_module
from kohakuterrarium.api.machines.paired.paired import PairedMachines
from kohakuterrarium.api.machines.paired.store import MachineStore
from kohakuterrarium.laboratory._internal.client import (
    ClientConnector,
    LinkChange,
)
from kohakuterrarium.laboratory._internal.handshake import read_hello, refuse
from kohakuterrarium.laboratory._internal.proof import is_at
from kohakuterrarium.laboratory._internal.protocol import (
    WelcomePayload,
    build_welcome,
)
from kohakuterrarium.laboratory._internal.transport.base import ConnectionClosed
from kohakuterrarium.laboratory._internal.transport.inproc import InProcTransport
from kohakuterrarium.laboratory.config import ClientConfig
from kohakuterrarium.laboratory.pairing.address import line_of
from kohakuterrarium.laboratory.pairing.joined import Joined, JoinedFile
from kohakuterrarium.laboratory.pairing.keys import new_key, public_of
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)

HERE, OLD = "https://here.example", "https://old.example"


class _Net:
    """Addresses of the internet, each answered by what a test puts there."""

    def __init__(self) -> None:
        self.tasks: list[asyncio.Task] = []
        # What came to an address after the first words of a machine.
        self.heard: list[bytes] = []

    async def put(self, origin: str, answer) -> None:
        server = await InProcTransport().serve(line_of(origin))

        async def serve() -> None:
            async for conn in server.connections():
                self.tasks.append(asyncio.create_task(answer(conn)))

        self.tasks.append(asyncio.create_task(serve()))


class _Host:
    """A KT and one machine that it let in."""

    def __init__(self, folder) -> None:
        self.folder = folder
        self.paired = PairedMachines(create_app().state, folder / "host")

    async def answer(self, conn) -> None:
        conn.trust = lambda: None
        hello = await read_hello(conn)
        await self.paired.let_in(conn, hello, HERE)

    async def pair(self, name: str = "desk") -> JoinedFile:
        key = new_key()
        kept = await self.paired.pair(name, public_of(key), None, HERE, ())
        file = JoinedFile(self.folder / name)
        host_key = public_of(await self.paired.host_key())
        file.write(Joined(kept.id, HERE, "host", host_key, key))
        return file

    def connected(self) -> list[str]:
        return [one["name"] for one in self.paired.rows() if one["connected"]]


@pytest.fixture
async def net():
    InProcTransport._clear_registry()
    net = _Net()
    yield net
    for task in net.tasks:
        task.cancel()
    await asyncio.gather(*net.tasks, return_exceptions=True)
    InProcTransport._clear_registry()


@pytest.fixture
async def host(net, tmp_path):
    host = _Host(tmp_path)
    await shared_node().open()
    await net.put(HERE, host.answer)
    yield host
    await host.paired.stop()
    await stop_shared()


@pytest.fixture
async def starts():
    """Starts the worker of a pairing; what became of it is in ``told``."""
    workers = []

    def start(file: JoinedFile, name: str = "desk") -> SimpleNamespace:
        told = []
        config = ClientConfig(name, "", "", reconnect_initial_delay_seconds=0.01)
        worker = ClientConnector(
            config,
            InProcTransport(),
            on_change=lambda change, why: told.append(change),
            joined=file,
        )
        workers.append((worker, asyncio.create_task(worker.start())))
        return SimpleNamespace(told=told)

    yield start
    for worker, task in workers:
        await worker.stop()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def test_a_machine_gets_in_until_it_is_removed_also_by_another_server(
    host, starts, monkeypatch, tmp_path
):
    """Else a lost laptop goes on until the server that holds its line starts again."""
    monkeypatch.setattr(paired_module, "LOOK_SECONDS", 0.01)
    desk = starts(await host.pair())
    lamp = starts(await host.pair("lamp"), "lamp")
    await wait_until(lambda: host.connected() == ["desk", "lamp"], what="both")
    other_server = MachineStore(tmp_path / "host" / "machines.json")
    other_server.remove(other_server.all()[0].id)
    await wait_until(lambda: desk.told[-1] is LinkChange.REMOVED, what="its end")
    assert host.connected() == ["lamp"] and lamp.told == [LinkChange.CONNECTED]


async def test_the_id_of_a_pairing_without_its_key_opens_nothing(host, starts):
    file = await host.pair()
    file.write(replace(file.read(), key=new_key()))
    thief = starts(file)
    await wait_until(lambda: thief.told, what="the answer")
    assert thief.told == [LinkChange.REMOVED] and host.connected() == []


async def _welcomes(conn) -> None:
    hello = await read_hello(conn)
    welcome = WelcomePayload("1.1", "3.0", "_host", hello.client_name, ())
    await conn.send_frame(build_welcome(welcome, to_node=hello.client_name).encode())


async def _says_removed(conn) -> None:
    await refuse(conn, await read_hello(conn), reason="removed", detail="host")


@pytest.mark.parametrize("stranger", [_welcomes, _says_removed, "a host", "between"])
async def test_a_stranger_at_an_old_address_is_told_nothing_and_ends_nothing(
    net, host, starts, tmp_path, stranger
):
    """``between``: it passes all messages on to the real host, and back."""
    file = await host.pair()
    known = file.read()
    file.write(replace(known, address=OLD))
    other = PairedMachines(create_app().state, tmp_path / "other")

    async def is_another_host(conn) -> None:
        conn.trust = lambda: None
        await other.let_in(conn, await read_hello(conn), OLD)

    async def stands_between(conn) -> None:
        there = await InProcTransport().connect(line_of(HERE))

        async def carry(one, to, heard) -> None:
            with suppress(ConnectionClosed):
                while data := await one.recv_frame():
                    heard.append(data)
                    await to.send_frame(data)

        await asyncio.gather(carry(conn, there, net.heard), carry(there, conn, []))

    known_ones = {"a host": is_another_host, "between": stands_between}
    await net.put(OLD, known_ones.get(stranger, stranger))
    assert not await is_at(InProcTransport(), file.read(), "desk")
    net.heard.clear()
    desk = starts(file)
    await wait_until(lambda: desk.told, what="the answer")
    assert desk.told == [LinkChange.NOT_YET] and host.connected() == []
    # Nothing but the first words of each try went on.
    assert not [data for data in net.heard if b"signature" in data]

    # It asks its own host as soon as it is given that one's address.
    file.move(HERE)
    await wait_until(lambda: host.connected() == ["desk"], what="desk")
