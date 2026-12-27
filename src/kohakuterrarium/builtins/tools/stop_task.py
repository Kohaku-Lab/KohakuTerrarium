"""Cancel direct, tool, or sub-agent jobs by identifier."""

import asyncio
from typing import Any

from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.core.jobs.job import CREATURE_STOPPED
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Seconds a call waits for the job to end, everything it started included.
END_SECONDS = 5.0


def _stopping(job_id: str) -> str:
    return (
        f"{job_id} is being stopped, with everything it started. Go on: there is "
        "nothing to check or to wait for."
    )


@register_builtin("stop_task")
class StopTaskTool(BaseTool):
    """Cancel a running background tool or sub-agent by job ID."""

    works = "here"
    changes_nothing = True
    needs_context = True

    @property
    def tool_name(self) -> str:
        return "stop_task"

    @property
    def description(self) -> str:
        return (
            "Cancel a running background job by id. Use it when its result is no "
            "longer needed or it has run too long."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "job_id": {
                    "type": "string",
                    "description": "ID of the job, as its start named it",
                },
            },
            "required": ["job_id"],
        }

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        job_id = args.get("job_id", "").strip()
        if not job_id:
            return ToolResult(error="job_id is required", exit_code=1)

        if not context or not context.agent:
            return ToolResult(error="Agent context required", exit_code=1)

        agent = context.agent
        manager = getattr(agent, "subagent_manager", None)
        task = agent.executor.get_task(job_id) or (manager and manager.get_task(job_id))
        # Direct jobs must finalize interruption state before other registries are tried.
        # The creature reads here that the job ended, so its end starts no turn.
        agent.executor.stopped_because(job_id, CREATURE_STOPPED)
        if not agent.stop_awaited_call(job_id):
            agent._end_quietly(job_id)
            if not await agent.executor.cancel(job_id):
                if manager is None or not await manager.cancel(
                    job_id, CREATURE_STOPPED
                ):
                    return self._not_running(agent, job_id)
        logger.info("Task cancellation requested", job_id=job_id)
        if task is not None:
            await asyncio.wait({task}, timeout=END_SECONDS)
        if task is not None and not task.done():
            return ToolResult(output=_stopping(job_id), exit_code=0)
        return ToolResult(output=f"Stopped {job_id}.", exit_code=0)

    def _not_running(self, agent: Any, job_id: str) -> ToolResult:
        manager = getattr(agent, "subagent_manager", None)
        status = agent.executor.get_status(job_id) or (
            manager and manager.get_status(job_id)
        )
        if not status:
            return ToolResult(error=f"Task not found: {job_id}", exit_code=1)
        return ToolResult(
            output=f"{job_id} is already {status.state.value}.", exit_code=0
        )
