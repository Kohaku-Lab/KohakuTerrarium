"""``Terrarium(served=True)``: what a creature asks waits, also while nobody looks."""

import asyncio

from kohakuterrarium.api.node import make_node
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.config.types import InputConfig, OutputConfig, ToolConfigItem
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.direct import answer_question, question_of
from kohakuterrarium.testing.llm import ScriptedLLM

from tests.helpers.waiting import wait_until

ASKS = "[/ask_user]\n@@question=Blue or red?\n[ask_user/]"


async def _unseen(engine, folder):
    """A creature that prints nowhere and asks in its first turn."""
    config = AgentConfig(
        name="ada",
        model="scripted",
        system_prompt="x",
        agent_path=folder,
        tools=[ToolConfigItem(name="ask_user", type="builtin")],
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
        tool_format="bracket",
    )
    creature = await engine.add_creature(config, pwd=str(folder))
    creature.agent.llm = creature.agent.controller.llm = ScriptedLLM([ASKS, "Done."])
    return creature


def _heard(creature):
    return str(creature.agent.controller.conversation.to_messages())


async def test_in_a_server_the_question_waits_for_a_late_answer(tmp_path):
    engine = Terrarium(served=True)
    ada = await _unseen(engine, tmp_path)
    turn = asyncio.create_task(ada.agent.run("go"))
    await wait_until(lambda: question_of(ada) is not None)
    assert question_of(ada).text == "Blue or red?"
    assert ada.turn_status()["state"] == "waiting"
    answer_question(question_of(ada), "blue", user="user")
    assert (await asyncio.wait_for(turn, 10)).text.strip().endswith("Done.")
    assert "blue" in _heard(ada)
    await engine.shutdown()


async def test_where_nobody_can_ever_answer_it_goes_on_at_once(tmp_path):
    engine = Terrarium()
    ada = await _unseen(engine, tmp_path)
    await asyncio.wait_for(ada.agent.run("go"), 10)
    assert "no responder" in _heard(ada)
    await engine.shutdown()


async def test_a_server_makes_its_engine_so(tmp_path):
    node = make_node(tmp_path / "sessions")
    ada = await _unseen(node.engine, tmp_path)
    assert ada.agent.output_router.answered_from_afar
    await node.engine.shutdown()
