"""Cancel direct, tool, or sub-agent jobs by identifier."""

from typing import Any

from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _stopping(job_id: str) -> str:
    return (
        f"{job_id} is being stopped, with everything it started. Go on: there is "
        "nothing to check or to wait for."
    )


@register_builtin("stop_task")
class StopTaskTool(BaseTool):
    """Cancel a running background tool or sub-agent by job ID."""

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

        # Direct jobs must finalize interruption state before other registries are tried.
        if agent._interrupt_direct_job(job_id):
            logger.info("Direct task cancellation requested", job_id=job_id)
            return ToolResult(output=_stopping(job_id), exit_code=0)

        cancelled = await agent.executor.cancel(job_id)
        if cancelled:
            logger.info("Tool task cancellation requested", job_id=job_id)
            return ToolResult(output=_stopping(job_id), exit_code=0)

        if hasattr(agent, "subagent_manager") and agent.subagent_manager:
            cancelled = await agent.subagent_manager.cancel(job_id)
            if cancelled:
                logger.info("Sub-agent cancellation requested", job_id=job_id)
                return ToolResult(
                    output=_stopping(job_id),
                    exit_code=0,
                )

        status = agent.executor.get_status(job_id)
        if not status and hasattr(agent, "subagent_manager") and agent.subagent_manager:
            status = agent.subagent_manager.get_status(job_id)
        if status:
            return ToolResult(
                output=f"Task {job_id} is already {status.state.value}",
                exit_code=0,
            )

        return ToolResult(error=f"Task not found: {job_id}", exit_code=1)
