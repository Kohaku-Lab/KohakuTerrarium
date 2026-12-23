"""A resumed model still calls a merged group tool by the name it knows."""

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM

TEXT_CALL = "[/group_stop_node]\n@@creature_id=kid\n[group_stop_node/]"


class _NativeCaller(ScriptedLLM):
    """Calls ``group_stop_node`` natively in its first reply."""

    last_tool_calls: list = []

    async def chat(self, *args, **kwargs):
        first = self.call_count == 0
        call = NativeToolCall("c1", "group_stop_node", '{"creature_id": "kid"}')
        self.last_tool_calls = [call] if first else []
        async for chunk in super().chat(*args, **kwargs):
            yield chunk


@pytest.mark.parametrize(
    "tool_format, llm",
    [
        ("bracket", ScriptedLLM([TEXT_CALL, "done"])),
        ("native", _NativeCaller(["stopping", "done"])),
    ],
)
async def test_a_call_by_the_former_name_acts(tool_format, llm):
    def config(name):
        return AgentConfig(name=name, system_prompt="x", tool_format=tool_format)

    async with Terrarium() as engine:
        lead = await engine.add_creature(config("lead"), io="none", llm=llm)
        kid = await engine.add_creature(
            config("kid"),
            graph=lead.graph_id,
            io="none",
            llm=ScriptedLLM(["ok"]),
            creature_id="kid",
            parent_creature_id=lead.creature_id,
        )
        assert kid.is_running
        await lead.agent.run("stop your helper")
        assert not kid.is_running
        assert kid.creature_id in engine.get_graph(lead.graph_id).creature_ids
