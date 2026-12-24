"""What the numbers of ``/api/metrics`` count, here and on the workers."""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium import tool
from kohakuterrarium.api.routes.metrics import read_metrics
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.node_link import node_under_test


@pytest.mark.parametrize("way", ("local", "cluster"))
async def test_sessions_creatures_connections_and_running_tools(tmp_path, way):
    begun, end = asyncio.Event(), asyncio.Event()

    @tool
    async def wait() -> str:
        """Wait for the test."""
        begun.set()
        await end.wait()
        return "done"

    async with Terrarium() as engine:

        async def add(name, **options):
            return await engine.add_creature(
                AgentConfig(name=name, tool_format="bracket"),
                tools=[wait],
                pwd=str(tmp_path),
                **options,
            )

        alice = await add("alice", llm=ScriptedLLM(["[/wait][wait/]", "ready"]))
        await add("bob", llm=ScriptedLLM([]), graph=alice.graph_id)
        await add("solo", llm=ScriptedLLM([]))
        alice.agent._mcp_manager = SimpleNamespace(
            _sessions={"one": object(), "two": object()}
        )
        async with node_under_test(engine, way) as node:

            async def gauges():
                found = (await read_metrics(node.service))["gauges"]
                return {name: found[name] for name in quiet}

            quiet = {"mcp_servers_connected": 2, "jobs_running": 0}
            if way == "local":
                quiet |= {
                    "sessions_open": 2,
                    "creatures_running": 1,
                    "terrariums_running": 1,
                    "agents_running": 3,
                }
            assert await gauges() == quiet
            turn = asyncio.create_task(alice.run("wait"))
            await asyncio.wait_for(begun.wait(), 10)
            assert await gauges() == {**quiet, "jobs_running": 1}
            end.set()
            await turn
            assert await gauges() == quiet
