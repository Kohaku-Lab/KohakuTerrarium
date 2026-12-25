"""Unit tests for :mod:`kohakuterrarium.studio.node.memory`, on this machine and over a link."""

import asyncio
import json

import pytest

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig, InputConfig
from kohakuterrarium.core.memory.model import CREATURE, USER
from kohakuterrarium.studio.node.attach.event_stream import StreamOutput
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.machines.node_link import WAYS, node_under_test


@pytest.fixture(params=WAYS)
async def node(request):
    engine = Terrarium()
    agent = Agent(
        AgentConfig(name="alice", input=InputConfig(type="none")),
        llm=ScriptedLLM(["ok"]),
    )
    await engine.add_creature(Creature(creature_id="alice", name="alice", agent=agent))
    async with node_under_test(engine, request.param) as found:
        found.agent = agent
        yield found


async def _ask(node, call, **args):
    args["creature_id"] = "alice"
    return await node.service.node_call(call, args, creature="alice")


async def test_the_user_reads_and_changes_notes_and_every_page_hears_of_it(node):
    frames: asyncio.Queue = asyncio.Queue()
    node.agent.output_router.add_secondary(
        StreamOutput("alice", frames, agent=node.agent)
    )
    first = node.agent.scratchpad.notes.write("plan", "one", CREATURE)
    (note,) = (await _ask(node, "memory.read"))["notes"]
    assert (note["name"], note["by"], note["change_id"]) == ("plan", CREATURE, first.id)

    saved = await _ask(node, "memory.write", name="plan", text="two", base=first.id)
    assert (saved["conflict"], saved["notes"][0]["by"]) == (None, USER)
    late = await _ask(node, "memory.write", name="plan", text="three", base=first.id)
    assert late["conflict"]["text"] == "two"
    assert node.agent.scratchpad.get("plan") == "two"

    heard = [frames.get_nowait() for _ in range(frames.qsize())]
    changed = [f for f in heard if f.get("activity_type") == "memory_changed"]
    assert len(changed) == 2, "the refused change is not one"
    assert "two" not in json.dumps(changed), "the text is only read on request"
