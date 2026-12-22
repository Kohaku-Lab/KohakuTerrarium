"""Dispatching a call: what the session log holds when the work begins."""

import asyncio
import sqlite3
import threading
from contextlib import closing
from pathlib import Path

import pytest

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.subagent.result import SubAgentJob, SubAgentResult
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.parsing import SubAgentCallEvent, ToolCallEvent
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM


class _Work:
    """Stands for a call's side effects; reads the file as a killed process
    would leave it when they begin."""

    def __init__(self, store: SessionStore) -> None:
        self.store = store
        self.begun = asyncio.Event()
        self.seen: list[dict] = []

    async def begin(self) -> None:
        self.begun.set()
        killed_path = Path(self.store.path).with_name("killed.kohakutr")
        with (
            closing(sqlite3.connect(self.store.path)) as source,
            closing(sqlite3.connect(killed_path)) as target,
        ):
            source.backup(target)
        with closing(SessionStore(killed_path)) as killed:
            self.seen = killed.get_events("scribe")

    def recorded(self, event_type: str) -> list[str]:
        return [e["name"] for e in self.seen if e["type"] == event_type]


class _WorkTool(BaseTool):
    tool_name = "work"
    description = "Work"
    execution_mode = ExecutionMode.DIRECT

    def __init__(self, work: _Work) -> None:
        super().__init__()
        self.work = work

    async def _execute(self, args, **kwargs) -> ToolResult:
        await self.work.begin()
        return ToolResult(output="done")


@pytest.mark.parametrize("kind", ["tool", "subagent"])
async def test_a_call_is_on_disk_before_its_work_begins(
    tmp_path: Path, monkeypatch, kind: str
):
    store = SessionStore(
        tmp_path / "s.kohakutr", flush_every_n_events=0, flush_every_n_seconds=0
    )
    store.init_meta("s", "agent", "", str(tmp_path), ["scribe"])
    config = AgentConfig(name="scribe", tools=[], plugins=[], tool_format="native")
    agent = Agent(config, llm=ScriptedLLM(["ok"]), pwd=str(tmp_path))
    agent.attach_session_store(store)
    await agent.start()
    work = _Work(store)
    call = {"_tool_call_id": "c1", "task": "dig"}
    if kind == "tool":
        tool = _WorkTool(work)
        agent.registry.register_tool(tool)
        agent.executor.register_tool(tool)
        dispatch = agent._dispatch_tool_event
        event = ToolCallEvent(name="work", args=call, raw="")
    else:
        manager = agent.subagent_manager
        manager.register(SubAgentConfig(name="work", description="Work", tools=[]))

        async def run_job(job, task):
            await work.begin()
            return SubAgentResult(success=True, output="done")

        monkeypatch.setattr(SubAgentJob, "run", run_job)
        dispatch = agent._dispatch_subagent_event
        event = SubAgentCallEvent(name="work", args=call, raw="")

    writes_go_on = threading.Event()
    store.submit(writes_go_on.wait)
    agent._session_output._record("text_chunk", {"content": "I will work"})
    dispatched = asyncio.create_task(
        dispatch(event, agent.controller, {}, [], {}, True)
    )
    try:
        for _ in range(200):
            await asyncio.sleep(0)
        assert not work.begun.is_set(), "the work began with no record of its call"
        writes_go_on.set()
        await dispatched
        await asyncio.wait_for(work.begun.wait(), 5)
        await asyncio.gather(*agent.executor._tasks.values())
        await asyncio.gather(*agent.subagent_manager._tasks.values())
        assert work.recorded(f"{kind}_call") == ["work"]
    finally:
        writes_go_on.set()
        await asyncio.gather(dispatched, return_exceptions=True)
        await agent.stop()
        store.close(update_status=False)
