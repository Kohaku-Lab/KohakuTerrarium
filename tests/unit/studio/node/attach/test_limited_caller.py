"""A caller with named folders is held to them where its creature runs.

Each test asks once on this machine and once over a link to a worker. ``mine`` is the
folder named for the machine of the creature, ``other`` one named for another machine.
"""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.studio.attach import io as io_mod
from kohakuterrarium.studio.node.attach import chat, terminal
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.limited import acting_as, typing_as
from kohakuterrarium.terrarium.service.node import registry
from kohakuterrarium.terrarium.service.open_folders import OpenFolders
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from kohakuterrarium.utils.limits import Limits, current_limits
from tests.helpers.machines.node_link import WAYS, node_under_test


@pytest.fixture
def folders(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    for name in ("mine", "other"):
        (tmp_path / name).mkdir()
    return SimpleNamespace(mine=tmp_path / "mine", other=tmp_path / "other")


@pytest.fixture(params=WAYS)
async def node(request, folders):
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    async with node_under_test(engine, request.param) as found:
        yield found


def _authority(node, folders) -> CommandAuthority:
    elsewhere = "w2" if node.node != "w2" else "w3"
    named = {
        node.node: OpenFolders((str(folders.mine),)),
        elsewhere: OpenFolders((str(folders.other),)),
    }
    return CommandAuthority("user:1", False, named)


def _limited(node, folders):
    """What the server puts around every request of a limited account."""
    authority = _authority(node, folders)
    scope = authority.on(node.node).open_here.scope
    return acting_as(lambda: authority, Limits(scope))


def _alice(node, folder):
    creature = node.engine.get_creature("alice")
    creature.agent._working_dir = str(folder)
    creature.agent.executor = SimpleNamespace(_working_dir=str(folder))
    return creature.creature_id


async def _open(node, name, creature_id):
    return await node.service.node_stream(
        name, {"creature_id": creature_id}, creature=creature_id
    )


async def test_no_terminal_even_in_an_open_folder(node, folders, monkeypatch):
    shells = []

    async def pty_session(socket, cwd):
        shells.append(cwd)

    monkeypatch.setattr(terminal, "pty_session", pty_session)
    alice = _alice(node, folders.mine)
    with _limited(node, folders):
        with pytest.raises(PermissionError, match="no terminal"):
            await _open(node, "attach.terminal", alice)
    assert shells == []

    async with await _open(node, "attach.terminal", alice) as stream:
        assert stream.setup == {"cwd": str(folders.mine)}
        async for _ in stream:
            pass
    assert shells == [str(folders.mine)], "an account without limits has one"


async def test_only_an_open_folder_is_watched(node, folders):
    with _limited(node, folders):
        alice = _alice(node, folders.other)
        with pytest.raises(WorkspaceFileError) as refused:
            await _open(node, "files.watch", alice)
        assert refused.value.code == "denied"
        alice = _alice(node, folders.mine)
        async with await _open(node, "files.watch", alice) as stream:
            assert stream.setup["root"] == str(folders.mine)

    alice = _alice(node, folders.other)
    async with await _open(node, "files.watch", alice) as stream:
        assert stream.setup["root"] == str(folders.other)


class _Socket:
    """Types ``line`` once, then waits."""

    def __init__(self, line):
        self._line = line

    async def receive_json(self):
        if self._line is None:
            await asyncio.Event().wait()
        line, self._line = self._line, None
        return {"type": "input", "content": line}

    async def send_json(self, frame):
        return None

    async def close(self, code=1000, reason=""):
        return None


@pytest.mark.parametrize("limited", [True, False])
async def test_a_typed_command_knows_the_folders_of_its_machine(
    node, folders, monkeypatch, limited
):
    ran = asyncio.get_running_loop().create_future()

    async def run_typed_command(agent, text, *, authority, **_):
        ran.set_result(authority)
        return {"type": "activity"}

    monkeypatch.setattr(chat, "is_typed_command", lambda *_: True)
    monkeypatch.setattr(chat, "run_typed_command", run_typed_command)
    creature = node.engine.get_creature("alice")
    rights = _authority(node, folders) if limited else CommandAuthority("user:1", True)
    serving = asyncio.create_task(
        io_mod.attach_io(
            _Socket("/cwd"), node.service, creature.graph_id, "alice", authority=rights
        )
    )
    try:
        authority = await asyncio.wait_for(ran, 10)
    finally:
        serving.cancel()
        await asyncio.wait({serving})
    assert (authority.principal, authority.is_operator) == ("user:1", not limited)
    here = OpenFolders((str(folders.mine),)) if limited else None
    assert authority.open_here == here


async def test_calls_and_jobs_carry_the_limits(node, folders, monkeypatch):
    monkeypatch.setattr(registry, "_operations", {})

    def refusals():
        limits = current_limits()
        if limits is None:
            return None
        return [limits.refusal(folder) for folder in (folders.mine, folders.other)]

    @registry.node_op("t.call")
    async def call(service):
        return refusals()

    @registry.node_op("t.job", job=True)
    async def job(service, *, progress):
        return refusals()

    for name in ("t.call", "t.job"):
        with _limited(node, folders):
            assert await node.service.node_call(name) == ["", "outside"]
        assert await node.service.node_call(name) is None


async def test_rights_without_folders_keep_the_limits_around_them(folders):
    named = {"_host": OpenFolders((str(folders.mine),))}
    outer = CommandAuthority("user:1", False, named)
    with acting_as(lambda: outer, Limits(OpenFolders().scope)):
        with typing_as(CommandAuthority("user:1")):
            assert current_limits() is not None
