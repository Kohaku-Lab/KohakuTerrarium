"""Who gets in with a key of its own: what stands between a lost laptop, or a stranger at
an address that KT had once, and the creatures."""

import asyncio
from contextlib import suppress
from dataclasses import replace
from types import SimpleNamespace

import pytest

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import connection, ensure_migrated
from kohakuterrarium.api.deps import shared_node, stop_shared
from kohakuterrarium.api.machines.home_door import HomeDoor
from kohakuterrarium.api.machines.paired import paired as paired_module
from kohakuterrarium.api.machines.paired.paired import PairedMachines
from kohakuterrarium.api.machines.paired.store import Machine, MachineStore
from kohakuterrarium.laboratory._internal.client import (
    ClientConnector,
    LinkChange,
    NameConflictError,
)
from kohakuterrarium.laboratory._internal.handshake import read_hello, refuse
from kohakuterrarium.laboratory._internal.proof import end_pairing, is_at
from kohakuterrarium.laboratory._internal.protocol import (
    HelloPayload,
    WelcomePayload,
    build_welcome,
)
from kohakuterrarium.laboratory._internal.transport.base import ConnectionClosed
from kohakuterrarium.laboratory._internal.transport.inproc import InProcTransport
from kohakuterrarium.laboratory.config import ClientConfig
from kohakuterrarium.laboratory.pairing.address import line_of
from kohakuterrarium.laboratory.pairing.earlier import read_earlier, shown_of
from kohakuterrarium.laboratory.pairing.joined import Joined, JoinedFile
from kohakuterrarium.laboratory.pairing.keys import new_key, public_of
from tests.helpers.machines.lab_sockets import TOKEN, join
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
        hello = await read_hello(conn)
        await self.paired.let_in(conn, hello, HERE)

    async def pair(self, name: str = "desk") -> JoinedFile:
        key = new_key()
        kept = await self.paired.pair(name, public_of(key), None, HERE)
        file = JoinedFile(self.folder / name)
        host_key = public_of(await self.paired.host_key())
        file.write(Joined(kept.id, HERE, "host", host_key, key))
        return file

    async def asks(
        self, name: str, *before: Joined, again=(), code="", account=None
    ) -> Machine:
        """Let a computer in that shows what it was here before; with ``code`` it shows
        what it had made for that other one."""
        body = {"code": "ABCD-EFGH", "key": public_of(new_key())}
        made_for = code or body["code"], body["key"]
        body |= shown_of(*made_for, before, again, again)
        earlier = read_earlier(body)
        return await self.paired.pair(name, body["key"], account, HERE, earlier)

    def names(self) -> list[str]:
        return [one["name"] for one in self.paired.rows()]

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

    def start(file: JoinedFile, name: str = "desk", computer="") -> SimpleNamespace:
        told, soon = [], {"reconnect_initial_delay_seconds": 0.01}
        config = ClientConfig(name, "", "", machine=computer, **soon)
        worker = ClientConnector(
            config,
            InProcTransport(),
            on_change=lambda change, why: told.append(change),
            joined=file,
        )
        task = asyncio.create_task(worker.start())
        workers.append((worker, task))
        return SimpleNamespace(told=told, ended=task.done)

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


async def test_a_lost_machine_that_knows_the_pass_code_is_told(host, starts, tmp_path):
    """Also under another name, after a restart, and until there is a new code."""
    laboratory = shared_node().laboratory
    with_code = InProcTransport()
    server = await with_code.serve("home")
    ends = asyncio.create_task(with_code.connect("home"))
    conn = await anext(aiter(server.connections()))
    hello = HelloPayload("1.1", "3.0", "laptop", "code", machine="the-laptop")
    await laboratory.accept(conn, hello)
    await (await ends).close()

    async def pairs(name: str, computer: str) -> str:
        """Its id, once it was in."""
        starts(await host.pair(name), name, computer)
        await wait_until(lambda: name in host.connected(), what=name)
        (known,) = [one for one in host.paired.store.all() if one.name == name]
        await wait_until(
            lambda: host.paired.store.get(known.id).computers == [computer],
            what="its id",
        )
        return known.id

    lost = await pairs("desk", "the-laptop")
    again = await pairs("again", "the-laptop")
    other = await pairs("lamp", "another")
    known = await host.paired.remove(lost)
    assert await host.paired.knows_code(known)
    assert not await host.paired.knows_code(await host.paired.remove(other))
    laboratory.knows_code.keep_only(())
    assert not await host.paired.knows_code(await host.paired.remove(again))


async def test_a_pairing_has_the_name_it_was_given_and_no_other(host, starts):
    """Else the holder of one key goes on as another machine that is off: it gets the
    conversations of that one, and what the user writes there."""
    await host.pair("desk")
    evil = await host.pair("evil")
    for name in ("desk", "other", "evil"):
        starts(evil, name)
        await wait_until(lambda: host.connected() == ["evil"], what="evil")
        assert shared_node().laboratory.alive_clients() == {"evil"}


@pytest.mark.parametrize("way", ["block", "disconnect"])
async def test_a_paired_machine_that_is_kept_out_stays_out_under_another_id(
    host, starts, way
):
    """It says itself which computer it is; what it proves is its pairing."""
    laboratory = shared_node().laboratory
    file, lamp = await host.pair("desk"), await host.pair("lamp")
    first = starts(file, "desk", "one computer")
    await wait_until(lambda: host.connected() == ["desk"], what="desk")
    if way == "block":
        await laboratory.block_client("desk")
    else:
        await laboratory.part_client("desk")
    await wait_until(lambda: host.connected() == [], what="its end")
    again = starts(file, "desk", "another computer")
    starts(lamp, "lamp", "the lamp")
    await wait_until(lambda: again.ended() or again.told, what="the answer")
    await wait_until(lambda: "lamp" in host.connected(), what="lamp")
    assert host.connected() == ["lamp"] and LinkChange.CONNECTED not in again.told
    assert first.told[0] is LinkChange.CONNECTED

    # Until the user lets it in again.
    laboratory.unblock_client("desk")
    laboratory.take_back("desk")
    starts(file, "desk", "a third computer")
    await wait_until(lambda: host.connected() == ["desk", "lamp"], what="desk again")


async def test_a_name_that_another_machine_had_is_not_given_again(host, tmp_path):
    """Whoever has the name of a machine has its conversations. A machine that came with
    the pass code and shows its id goes on under the name it had."""
    laboratory = shared_node().laboratory
    laboratory.names.add("lamp", "the-lamp")
    laboratory.names.add("old", "")

    async def name_of(name: str, *again: str) -> str:
        return (await host.asks(name, again=again)).name

    assert await name_of("lamp", "another", "") == "lamp-2"
    assert await name_of("old", "") == "old-2"
    assert await name_of("lamp", "the-lamp") == "lamp"
    assert await name_of("new") == "new"
    # Two that want the same name at the same time get two.
    both = await asyncio.gather(name_of("twin"), name_of("twin"))
    assert sorted(both) == ["twin", "twin-2"]


async def test_who_was_a_paired_machine_is_shown_by_its_key_and_not_by_its_ids(
    host, starts
):
    """Every host that a computer goes to hears its ids. Else that one ends the pairing
    with another host, or gets the name and with it the conversations."""
    file = await host.pair("desk")
    starts(file, "desk", "the-desk")
    known = file.read().id
    was_in = lambda: host.paired.store.get(known).computers == ["the-desk"]
    await wait_until(was_in, what="desk")
    mine = file.read()

    knows_ids = replace(mine, key=new_key())
    assert (await host.asks("desk", knows_ids, again=["the-desk"])).name == "desk-2"
    # What it showed another host is not good here.
    another = replace(mine, host_key=public_of(new_key()))
    assert (await host.asks("desk", another)).name == "desk-3"
    assert (await host.asks("desk", mine, code="WXYZ-WXYZ")).name == "desk-4"
    assert host.names()[0] == "desk" and host.connected() == ["desk"]

    # Nor once the desk was removed.
    await host.paired.remove(known)
    assert (await host.asks("desk", knows_ids, again=["the-desk"])).name == "desk-5"
    assert (await host.asks("desk", mine)).name == "desk"


async def test_a_machine_that_joins_anew_takes_the_place_of_its_earlier_pairing(host):
    """Also under another name; its first name is kept for it."""
    file = await host.pair("desk")
    first, key = file.read(), new_key()
    shown = shown_of("ABCD-EFGH", public_of(key), [first], (), ())
    earlier = read_earlier({"code": "ABCD-EFGH", "key": public_of(key), **shown})
    second = await host.paired.pair("table", public_of(key), None, HERE, earlier)
    assert host.names() == ["table"]
    shared_node().laboratory.names.add("desk", "")
    assert (await host.asks("desk")).name == "desk-2"
    now = replace(first, id=second.id, key=key)
    assert (await host.asks("desk", now)).name == "desk"
    assert host.names() == ["desk-2", "desk"]


async def test_machines_from_before_accounts_are_those_of_the_first_administrator(
    host,
):
    """Both have one laboratory. Else an id is enough for the name after accounts are on."""
    mine = (await host.pair("desk")).read()
    shared_node().laboratory.names.add("desk", "the-desk")
    state = host.paired._app
    state.auth_config = AuthConfig(multi_user="required", bcrypt_rounds=4)
    ensure_migrated()
    with connection() as conn:
        ada = create_user(conn, "ada", "x", role="admin", bcrypt_rounds=4)
    knows_ids = replace(mine, key=new_key())
    stranger = await host.asks("desk", knows_ids, again=["the-desk"], account=ada.id)
    assert (stranger.name, host.names()) == ("desk-2", ["desk", "desk-2"])
    assert (await host.asks("desk", mine, account=ada.id)).name == "desk"
    assert host.names() == ["desk-2", "desk"]


async def test_a_machine_that_leaves_cannot_come_in_with_its_key(host, starts):
    """Else whoever gets its folder is that machine. Its key still gives the name back."""
    mine = (await host.pair("desk")).read()
    line = InProcTransport()
    assert not await end_pairing(line, replace(mine, key=new_key()), "desk")
    assert host.names() == ["desk"]
    assert await end_pairing(line, mine, "desk")
    assert host.names() == []
    found = JoinedFile(host.folder / "found")
    found.write(mine)
    thief = starts(found)
    await wait_until(lambda: thief.told, what="the answer")
    assert thief.told == [LinkChange.REMOVED]
    assert await end_pairing(line, mine, "desk"), "there is nothing left to do"
    assert (await host.asks("desk", mine)).name == "desk"


async def test_a_name_comes_back_from_a_host_that_did_not_know_its_machine(host):
    """As one of 3.0.0 does not: the computer keeps the keys it had before."""
    file = await host.pair("desk")
    key = new_key()
    unknown = await host.paired.pair("desk", public_of(key), None, HERE)
    assert unknown.name == "desk-2"
    file.write(replace(file.read(), id=unknown.id, key=key))
    assert (await host.asks("desk", file.read(), *file.left())).name == "desk"
    assert host.names() == ["desk"]


async def test_the_pass_code_does_not_give_the_name_of_a_paired_machine(host, starts):
    """Not while that one is off either, or was removed: then only its own worker may
    have the name. Any other name joins as it always did."""
    app = create_app()
    app.state.lab_token, app.state.lab_mode = TOKEN, "lab-host"
    app.state.remote_access = SimpleNamespace(
        machines=SimpleNamespace(paired=host.paired)
    )
    file = await host.pair("desk")
    starts(file, "desk", "the-desk")
    known = lambda: host.paired.store.get(file.read().id).computers
    await wait_until(known, what="the id of its worker")
    door = HomeDoor(app.state)
    await door.open("127.0.0.1", 0)
    try:
        with pytest.raises(NameConflictError):
            await join(door, "desk")
        await host.paired.remove(file.read().id)
        # Nobody ever came under this name: it is kept for nobody.
        await host.paired.remove((await host.pair("lamp")).read().id)
        with pytest.raises(NameConflictError):
            await join(door, "desk")
        for name, machine in (("lamp", ""), ("desk", "the-desk")):
            worker = await join(door, name, machine=machine)
            assert shared_node().laboratory.alive_clients() == {name}
            await worker.stop()
    finally:
        await door.close()


async def test_two_servers_at_the_first_use_have_one_key(tmp_path):
    """Else the machines of one of them never find their host again."""
    servers = [PairedMachines(create_app().state, tmp_path) for _ in range(6)]
    keys = await asyncio.gather(*(one.host_key() for one in servers))
    assert len(set(keys)) == 1


async def test_since_when_a_host_is_not_reached_outlives_a_restart(tmp_path):
    file = JoinedFile(tmp_path)
    file.tell("connected")
    file.tell("lost")
    since = file.state()["at"]
    for why in ("no answer", "no such name"):
        JoinedFile(tmp_path).tell("not_yet", why)
    assert file.state()["at"] == since
    file.tell("connected")
    file.tell("lost")
    assert file.state()["at"] > since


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
