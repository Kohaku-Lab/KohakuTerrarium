"""Attach terminal notices during a real turn handoff."""

import asyncio

from kohakuterrarium import Agent, Terrarium
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.studio.node.attach.input_ops import _process_input
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.waiting import wait_until


class HandoffLLM(ScriptedLLM):
    def __init__(self):
        super().__init__(["OK"])
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.followup_started = asyncio.Event()
        self.followup_release = asyncio.Event()

    async def chat(self, messages, **kwargs):
        if not self.started.is_set():
            self.started.set()
            await self.release.wait()
        else:
            self.followup_started.set()
            await self.followup_release.wait()
        async for chunk in super().chat(messages, **kwargs):
            yield chunk


async def test_previous_input_cannot_mark_a_new_turn_idle(tmp_path):
    config = tmp_path / "config.yaml"
    config.write_text("name: handoff\nsystem_prompt: offline\ninput: {type: none}\n")
    llm = HandoffLLM()
    agent = await Agent.build(str(config), llm=llm, io="headless", pwd=tmp_path)
    await agent.start()
    queue = asyncio.Queue()
    first = asyncio.create_task(_process_input(agent, "first", queue, "handoff", "p1"))
    try:
        await asyncio.wait_for(llm.started.wait(), 10)
        second = asyncio.create_task(agent.run("second", timeout=5))
        # Let the awaiting input reach the inbox while the first turn is gated.
        for _ in range(3):
            await asyncio.sleep(0)
        assert len(agent._event_inbox) == 1
        agent.interrupt()
        llm.release.set()
        await asyncio.wait_for(llm.followup_started.wait(), 10)
        await asyncio.wait_for(first, 10)
        assert agent.is_processing
        assert queue.empty(), "An old input emitted idle during the next turn"
        llm.followup_release.set()
        assert (await second).text == "OK"
    finally:
        llm.release.set()
        llm.followup_release.set()
        await agent.stop()


async def test_wake_starts_a_stopped_agent_before_its_input_runs(tmp_path):
    config = tmp_path / "config.yaml"
    config.write_text("name: sleeper\nsystem_prompt: offline\ninput: {type: none}\n")
    agent = await Agent.build(
        str(config), llm=ScriptedLLM(["awake"]), io="headless", pwd=tmp_path
    )
    queue = asyncio.Queue()
    await _process_input(agent, "refused", queue, "sleeper", "p0")
    refused = queue.get_nowait()
    assert refused["type"] == "error" and "not running" in refused["content"]

    async def failing_wake():
        raise RuntimeError("start failed")

    await _process_input(agent, "x", queue, "sleeper", "p1", wake=failing_wake)
    assert queue.get_nowait()["content"] == "start failed"
    assert [m["role"] for m in agent.conversation_history] == ["system"]
    try:
        await _process_input(agent, "hello", queue, "sleeper", "p2", wake=agent.start)
        assert queue.get_nowait()["type"] == "idle"
        assert agent.conversation_history[-1]["content"] == "awake"
    finally:
        await agent.stop()


async def test_an_input_sent_twice_counts_once_for_its_creature(tmp_path):
    async with Terrarium(pwd=str(tmp_path)) as engine:
        service = LocalTerrariumService(engine)
        creatures = [
            await engine.add_creature(
                AgentConfig(name=name, system_prompt="offline"),
                llm=ScriptedLLM(["ok"] * 3),
            )
            for name in ("alice", "bob")
        ]

        async def type_(creature, text, sent_as):
            await service.node_call(
                "attach.input",
                {
                    "session_id": creature.graph_id,
                    "creature_id": creature.creature_id,
                    "called": creature.name,
                    "authority": {"principal": "", "is_operator": True},
                    "frame": {"type": "input", "content": text, "confirm": sent_as},
                },
            )

        def heard(creature):
            said = creature.agent.conversation_history
            return [one["content"] for one in said if one["role"] == "user"]

        # The ids are the client's own: two creatures may get the same one.
        for creature in creatures:
            await type_(creature, "one", "1")
            await type_(creature, "one", "1")
            await type_(creature, "two", "2")
        for creature in creatures:
            await wait_until(lambda: "two" in str(heard(creature)[-1:]), timeout=5)
            assert str(heard(creature)).count("one") == 1
