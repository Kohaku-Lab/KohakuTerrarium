"""A live engine with two creatures, a channel and a session file."""

import asyncio

import pytest

from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.config.types import InputConfig, OutputConfig
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM


def creature_config(name, tmp_path):
    return AgentConfig(
        name=name,
        model="scripted",
        system_prompt="x",
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
        include_hints_in_prompt=False,
    )


async def two_creatures(engine, tmp_path, **kwargs):
    """``ada``, privileged, and ``bob`` on the channel ``plans``."""
    ada = await engine.add_creature(
        creature_config("ada", tmp_path), pwd=str(tmp_path), **kwargs
    )
    bob = await engine.add_creature(
        creature_config("bob", tmp_path),
        pwd=str(tmp_path),
        graph=ada.graph_id,
        is_privileged=False,
    )
    await engine.connect(ada, bob, channel="plans")
    return ada, bob


def script(creature, *answers):
    """Give ``creature`` fixed answers; returns the model with its call log."""
    llm = ScriptedLLM(list(answers))
    creature.agent.llm = creature.agent.controller.llm = llm
    return llm


async def until(condition, seconds=5.0):
    """Wait for ``condition()`` to hold."""
    async with asyncio.timeout(seconds):
        while not condition():
            await asyncio.sleep(0.01)


@pytest.fixture
async def graph(tmp_path):
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    ada, bob = await two_creatures(engine, tmp_path)
    yield engine, ada, bob
    await engine.shutdown()


@pytest.fixture
async def graph_without_session(tmp_path):
    engine = Terrarium()
    ada, bob = await two_creatures(engine, tmp_path)
    yield engine, ada, bob
    await engine.shutdown()
