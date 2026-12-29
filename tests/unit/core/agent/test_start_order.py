"""Agent.start(): plugins are loaded before the first queued event is processed."""

import asyncio
import threading

from kohakuterrarium import Agent
from kohakuterrarium.core.agent import startup
from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.core.incoming.inbox import EventEnvelope
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.testing.llm import ScriptedLLM


class RecordingPlugin(BasePlugin):
    name = "recording"

    def __init__(self, log: list[str]):
        super().__init__()
        self.log = log

    async def on_load(self, context) -> None:
        self.log.append("load:begin")
        await asyncio.sleep(0.05)
        self.log.append("load:end")

    async def pre_llm_call(self, messages, **kwargs):
        self.log.append("llm")
        return None


async def test_event_queued_before_start_waits_for_plugins_to_load(tmp_path):
    config = tmp_path / "config.yaml"
    config.write_text(
        "name: order\nsystem_prompt: offline\ninput: {type: none}\noutput: {type: stdout}\n"
    )
    log: list[str] = []
    agent = await Agent.build(
        str(config),
        llm=ScriptedLLM(["done"]),
        io="headless",
        pwd=tmp_path,
        plugins=[RecordingPlugin(log)],
    )
    agent._event_inbox.put(EventEnvelope(create_user_input_event("hello")))

    await agent.start()
    try:
        for _ in range(3000):
            if "llm" in log:
                break
            await asyncio.sleep(0.01)
    finally:
        await agent.stop()

    assert log[:3] == ["load:begin", "load:end", "llm"]


class _LateClient(ScriptedLLM):
    """A model whose client takes a while to prepare."""

    def __init__(self):
        super().__init__(["done"])
        self.client_prepared = False
        self.prepared_in = []

    def prepare_client(self) -> None:
        self.prepared_in.append(threading.get_ident())
        self.client_prepared = True


async def _started(tmp_path, llm):
    (tmp_path / "config.yaml").write_text("name: early\nsystem_prompt: offline\n")
    agent = await Agent.build(str(tmp_path), llm=llm, io="headless", pwd=tmp_path)
    await agent.start()
    return agent


async def test_the_model_is_prepared_beside_the_event_loop_before_anyone_asks(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(startup, "PREPARE_MODEL_AFTER_S", 0)
    llm = _LateClient()
    agent = await _started(tmp_path, llm)
    try:
        async with asyncio.timeout(30):
            while not llm.prepared_in:
                await asyncio.sleep(0.01)
    finally:
        await agent.stop()
    assert llm.prepared_in != [threading.get_ident()]
    assert llm.call_count == 0


async def test_a_creature_that_stopped_prepares_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(startup, "PREPARE_MODEL_AFTER_S", 0.05)
    llm = _LateClient()
    agent = await _started(tmp_path, llm)
    await agent.stop()
    await asyncio.sleep(0.1)
    assert llm.prepared_in == []
