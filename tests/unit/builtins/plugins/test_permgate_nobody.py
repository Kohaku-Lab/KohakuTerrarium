"""permgate where nobody can be asked: the model and the caller hear why."""

import pytest

from kohakuterrarium.builtins.plugins.permgate.plugin import PermGatePlugin
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig, ToolConfigItem
from kohakuterrarium.errors import TurnTimeoutError
from kohakuterrarium.testing.llm import ScriptedLLM

CALL = "[/glob]\n@@pattern=*.py\n[glob/]"
NOBODY = "nobody was here to answer: Allow tool: glob?"


async def _agent(tmp_path, script, **options):
    llm = ScriptedLLM(script)
    agent = await Agent.build(
        AgentConfig(
            name="gated",
            agent_path=tmp_path,
            tool_format="bracket",
            tools=[ToolConfigItem(name="glob")],
        ),
        llm=llm,
        io="headless",
        pwd=str(tmp_path),
        plugins=[PermGatePlugin(**options)],
    )
    await agent.start()
    return agent, llm


async def test_a_turn_that_ran_out_of_time_says_what_it_waited_for(tmp_path):
    agent, llm = await _agent(tmp_path, [CALL, "I could not look.", CALL])
    try:
        result = await agent.run("look", timeout=0.5, raise_on_error=False)
        assert (result.status, result.text) == ("timeout", "")
        assert NOBODY in result.error

        assert (await agent.run("and?", timeout=20)).text == "I could not look."
        assert NOBODY in str(llm.call_log[-1])
        assert "User manually interrupted" not in str(llm.call_log[-1])

        with pytest.raises(TurnTimeoutError, match="nobody was here to answer"):
            await agent.run("again", timeout=0.5)
    finally:
        await agent.stop()


async def test_a_question_that_ran_out_of_time_tells_the_model(tmp_path):
    agent, llm = await _agent(tmp_path, [CALL, "I could not look."], timeout_s=0.1)
    try:
        assert (await agent.run("look", timeout=20)).text == "I could not look."
        assert f"glob did not run, because {NOBODY}" in str(llm.call_log[-1])
    finally:
        await agent.stop()


async def test_with_somebody_there_the_words_stay_as_they_are(tmp_path):
    agent, llm = await _agent(tmp_path, [CALL, "ok"], timeout_s=0.1)
    agent.output_router.note_answer()
    try:
        await agent.run("look", timeout=20)
        assert "no response for glob within 0.1s" in str(llm.call_log[-1])
    finally:
        await agent.stop()
