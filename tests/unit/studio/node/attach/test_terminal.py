"""A real shell of a creature ends with its client, its node or its host."""

import asyncio
import os
import re
from types import SimpleNamespace

import pytest

from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.machines.node_link import WAYS, node_under_test

psutil = pytest.importorskip("psutil")

PID_COMMAND = "echo kt-$PID-end\r" if os.name == "nt" else "echo kt-$$-end\r"


@pytest.fixture
async def engine(tmp_path):
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    agent = engine.get_creature("alice").agent
    agent.executor = SimpleNamespace(_working_dir=str(tmp_path))
    return engine


async def _open_shell(node):
    """A terminal stream and the process number of its shell."""
    alice = node.engine.get_creature("alice").creature_id
    stream = await node.service.node_stream(
        "attach.terminal", {"creature_id": alice}, creature=alice
    )
    await stream.send({"type": "resize", "rows": 30, "cols": 120})
    await stream.send({"type": "input", "data": PID_COMMAND})
    shown = ""
    async with asyncio.timeout(40):
        async for frame in stream:
            shown += frame["data"]
            if found := re.search(r"kt-(\d+)-end", shown):
                return stream, int(found[1])
    raise AssertionError(shown)


async def _ended(pid):
    async with asyncio.timeout(10):
        while psutil.pid_exists(pid):
            await asyncio.sleep(0.05)


@pytest.mark.parametrize("way", WAYS)
async def test_leaving_ends_the_shell(engine, way, tmp_path):
    async with node_under_test(engine, way) as node:
        stream, pid = await _open_shell(node)
        assert stream.setup == {"cwd": str(tmp_path)}
        await stream.aclose()
        await _ended(pid)


@pytest.mark.parametrize("way", WAYS)
async def test_the_stream_ends_with_the_shell(engine, way):
    async with node_under_test(engine, way) as node:
        stream, pid = await _open_shell(node)
        await stream.send({"type": "input", "data": "exit\r"})
        async with asyncio.timeout(10):
            async for _ in stream:
                pass
        await _ended(pid)


@pytest.mark.parametrize("way", ["linked", "socket"])
async def test_a_broken_link_ends_the_shell(engine, way):
    async with node_under_test(engine, way) as node:
        stream, pid = await _open_shell(node)
        await node.cut()
        with pytest.raises(NodeLostError):
            async with asyncio.timeout(10):
                async for _ in stream:
                    pass
        await _ended(pid)
