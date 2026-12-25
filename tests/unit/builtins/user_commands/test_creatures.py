"""The commands that act on the creatures of an engine: stop, start, channels, spawn."""

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.builtins.tools import BashTool
from kohakuterrarium.builtins.user_commands import get_builtin_user_command
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.testing.llm import ScriptedLLM


@pytest.fixture
async def engine(tmp_path):
    async with Terrarium() as engine:
        for name in ("alice", "bob"):
            await engine.add_creature(
                AgentConfig(name=name, system_prompt="plain"),
                llm=ScriptedLLM([]),
                io="headless",
                pwd=str(tmp_path),
                start=True,
            )
        yield engine


def _named(engine, name):
    (creature,) = (one for one in engine.list_creatures() if one.name == name)
    return creature


async def _say(engine, line, focus="alice"):
    """What the command says, or its error."""
    name, _, args = line.partition(" ")
    command = get_builtin_user_command(name)
    creature = _named(engine, focus)
    extra = {"creature_id": creature.creature_id}
    if getattr(command, "needs_engine", False):
        extra["engine"] = engine
    result = await command.execute(
        args, UserCommandContext(agent=creature.agent, extra=extra)
    )
    return result.error or result.output


async def test_a_creature_stops_and_starts_by_name_or_as_the_one_in_front(engine):
    alice, bob = _named(engine, "alice"), _named(engine, "bob")
    assert await _say(engine, "stop bob") == "Stopped bob"
    assert (alice.is_running, bob.is_running) == (True, False)
    assert await _say(engine, "stop bob") == "bob is already stopped"
    assert await _say(engine, "stop") == "Stopped alice"
    assert await _say(engine, "start bob") == "Started bob"
    assert (alice.is_running, bob.is_running) == (False, True)
    assert await _say(engine, "start bob") == "bob is already running"
    for command in ("stop", "start"):
        assert await _say(engine, f"{command} nobody") == "unknown creature: nobody"


async def test_the_channels_are_those_of_the_one_in_front(engine):
    await engine.connect(
        _named(engine, "alice"), _named(engine, "bob"), channel="tasks"
    )
    assert "send:   tasks" in await _say(engine, "channels")
    assert "listen: tasks" in await _say(engine, "channels", focus="bob")


async def test_a_running_command_is_among_the_jobs(engine):
    assert await _say(engine, "jobs") == "No running jobs"
    executor = _named(engine, "alice").agent.executor
    executor.register_tool(BashTool())
    job = await executor.submit("bash", {"command": ": ; sleep 60"})
    try:
        shown = (await _say(engine, "jobs")).splitlines()[1].split()
        assert shown == ["tool", "bash", job]
    finally:
        await executor.cancel(job)


async def test_only_a_privileged_one_spawns_into_its_own_graph(engine, tmp_path):
    recipe = tmp_path / "worker"
    recipe.mkdir()
    (recipe / "config.yaml").write_text("name: worker\n", encoding="utf-8")
    alice = _named(engine, "alice")
    alice.is_privileged = False
    assert "privileged" in await _say(engine, f"spawn {recipe}")
    assert len(engine.list_creatures()) == 2

    alice.is_privileged = True
    assert (await _say(engine, "spawn")).startswith("Usage:")
    assert await _say(engine, f"spawn {recipe}") == "Spawned worker"
    worker = _named(engine, "worker")
    assert worker.graph_id == alice.graph_id
    # it never reads the terminal of the one in front
    assert type(worker.agent.input).__name__ != "CLIInput"
