"""A creature that leaves while a sub-agent of it works in the background."""

import asyncio
import json
from pathlib import Path

from kohakuterrarium import tool
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.waiting import wait_until

SPENT = {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110}


class _SlowGoodbye(BasePlugin):
    """Takes its time to stop, during which the tool of the sub-agent ends."""

    name = "slow-goodbye"

    def __init__(self, seen: asyncio.Event) -> None:
        super().__init__()
        self.seen = seen
        self.heard: list[tuple] = []

    async def post_subagent_run(self, result, **kwargs):
        self.heard.append((kwargs["name"], result.interrupted, result.total_tokens))

    async def on_agent_stop(self):
        self.seen.set()
        for _ in range(50):
            await asyncio.sleep(0)
        self.heard.append(("stopped",))


async def leave_while_a_subagent_works(folder: Path, how: str) -> None:
    """``how`` is the engine's way to let the creature go.

    Nobody asks a model after it began, plugins hear that the sub-agent ended, and
    the session keeps what it did and spent, as stopped.
    """
    looking, seen = asyncio.Event(), asyncio.Event()

    @tool
    async def look() -> str:
        """Look at one more file."""
        looking.set()
        await seen.wait()
        await asyncio.sleep(0)
        return "a file"

    asks = ScriptedLLM(["[/scout]\nlook around[scout/]", "I wait for it."])
    works = ScriptedLLM(
        [
            ScriptEntry("Found one.\n[/look][look/]", usage={**SPENT, "cost_usd": 0.25})
            for _ in range(9)
        ]
    )
    goodbye = _SlowGoodbye(seen)
    async with Terrarium(session_dir=folder) as engine:
        keeper = await engine.add_creature(
            AgentConfig(name="keeper", tool_format="bracket"),
            llm=asks,
            tools=[look],
            io="headless",
            pwd=str(folder),
            start=True,
        )
        agent = keeper.agent
        agent.plugins.register(goodbye)
        scout = SubAgentConfig(name="scout", description="Looks.", tools=["look"])
        agent.subagent_manager.register(scout)
        agent.registry.register_subagent("scout", scout)
        agent.subagent_manager.llm = works
        await keeper.run("Have a look", timeout=20)
        await asyncio.wait_for(looking.wait(), 20)
        await wait_until(lambda: not agent.is_processing, timeout=20)
        asked = (asks.call_count, works.call_count)
        await (engine.shutdown() if how == "shutdown" else getattr(engine, how)(keeper))
        assert (asks.call_count, works.call_count) == asked
        assert goodbye.heard == [("scout", True, 110), ("stopped",)]

    [path] = folder.glob("*.kohakutr")
    store = SessionStore(str(path))
    try:
        [end] = [
            event
            for event in store.get_events("keeper")
            if event["type"] == "subagent_result"
        ]
        assert end["final_state"] == "interrupted" and "stopped" in end["error"]
        assert (end["total_tokens"], end["cost_usd"]) == (110, 0.25)
        [run] = store.list_subagent_runs(parent="keeper")
        meta = run["meta"]
        assert run["job_id"] == end["job_id"] and meta["cost_usd"] == 0.25
        assert meta["interrupted"] and not meta["success"]
        kept = json.loads(store.load_subagent_conversation("keeper", "scout", 0))
        assert "Found one." in json.dumps(kept)
    finally:
        store.close()
    if how == "remove_creature":
        return
    async with await Terrarium.resume(str(path)) as engine:
        [back] = engine.list_creatures()
        assert not back.agent.subagent_manager.get_running_jobs()
        history = await LocalTerrariumService(engine).chat_history(back.creature_id)
        ends = [e for e in history["events"] if e["type"] == "subagent_result"]
        assert [e["final_state"] for e in ends] == ["interrupted"]
