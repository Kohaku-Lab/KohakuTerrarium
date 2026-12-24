"""What the roster says of a creature: at work, waiting for the user, idle or stopped."""

import asyncio

from kohakuterrarium import Terrarium
from kohakuterrarium.builtins.cli_rich.creature_status import derive_status
from kohakuterrarium.builtins.tools import BashTool
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.waiting import wait_until


async def test_the_status_follows_a_creature_through_its_turn(tmp_path):
    llm = ScriptedLLM(["[/bash]\n: ; sleep 60\n[bash/]", "Stopped."])
    llm.model = "gpt-4o"
    async with Terrarium() as engine:
        creature = await engine.add_creature(
            AgentConfig(name="alice", system_prompt="plain", tool_format="bracket"),
            llm=llm,
            tools=[BashTool()],
            io="headless",
            pwd=str(tmp_path),
            start=True,
        )

        def status():
            found = derive_status(creature)
            return found.state, found.activity

        assert status() == ("idle", "idle")
        assert derive_status(creature).model == "gpt-4o"

        turn = asyncio.create_task(creature.run("wait a minute"))
        await wait_until(lambda: "bash" in status()[1], what="the status", timeout=8)
        assert status() == ("working", "bash")

        # a question goes before the work that it stops
        router = creature.agent.output_router
        question = OutputEvent(
            type="confirm",
            id="q1",
            interactive=True,
            payload={"prompt": "Shall I go on with the " + "very " * 20 + "end?"},
        )
        asked = asyncio.create_task(router.emit_and_wait(question))
        await wait_until(lambda: status()[0] == "waiting", what="the status", timeout=8)
        assert status()[1].startswith("needs: Shall I go on with the very")
        assert len(status()[1]) <= 50 and status()[1].endswith("…")
        router.submit_reply(UIReply(event_id="q1", action_id="yes"))
        await asked
        assert status()[0] == "working"

        creature.agent.interrupt()
        await turn
        await wait_until(
            lambda: status() == ("idle", "idle"), what="the status", timeout=8
        )
        await engine.stop(creature)
        assert status() == ("stopped", "stopped")
        assert derive_status(creature).model == "gpt-4o"
