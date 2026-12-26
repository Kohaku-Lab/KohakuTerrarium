"""What the task of a job ends with."""

import asyncio

import pytest

from kohakuterrarium.core.jobs.executor import Executor
from kohakuterrarium.core.jobs.job import JobStore
from kohakuterrarium.core.tools.dispatch import start_tool_task
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult
from kohakuterrarium.parsing import ToolCallEvent
from tests.helpers.waiting import DEFAULT_TIMEOUT


class _GatedTool(BaseTool):
    def __init__(self, *, error=None):
        super().__init__()
        self.error = error
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    @property
    def tool_name(self):
        return "gated"

    @property
    def description(self):
        return "A gated tool result."

    async def _execute(self, args, **kwargs):
        self.started.set()
        await self.release.wait()
        return ToolResult(output="payload", error=self.error)


@pytest.mark.parametrize("fault", [None, "failure"])
async def test_a_job_brings_its_result_when_its_store_keeps_none(fault):
    executor = Executor(JobStore(max_completed=0))
    tool = _GatedTool(error=fault)
    executor.register_tool(tool)
    call = ToolCallEvent(name=tool.tool_name, args={}, raw="")
    job_id, task = await start_tool_task(executor, call)
    await asyncio.wait_for(tool.started.wait(), DEFAULT_TIMEOUT)
    tool.release.set()
    result = await asyncio.wait_for(task, DEFAULT_TIMEOUT)
    assert (result.job_id, result.output) == (job_id, "payload")
    assert (result.error, result.success) == (fault, fault is None)
    assert executor.get_result(job_id) is None


async def test_a_call_that_cannot_start_is_a_job_that_failed():
    call = ToolCallEvent(name="nowhere", args={}, raw="")
    job_id, task = await start_tool_task(Executor(JobStore()), call)
    result = await task
    assert result.job_id == job_id and "nowhere" in result.error
