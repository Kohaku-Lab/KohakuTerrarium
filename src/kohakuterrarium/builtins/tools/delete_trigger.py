"""Stop and remove triggers installed on the current agent.

Triggers are managed separately from executor and sub-agent jobs, so task
cancellation cannot remove them.
"""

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


def _there(agent: Any) -> str:
    """What could be removed instead."""
    names = [one.trigger_id for one in agent.trigger_manager.list()]
    return f"There are: {', '.join(names)}" if names else "There is none now."


@register_builtin("delete_trigger")
class DeleteTriggerTool(BaseTool):
    """Stop and remove a trigger by id."""

    works = "here"
    needs_context = True

    @property
    def tool_name(self) -> str:
        return "delete_trigger"

    @property
    def description(self) -> str:
        return (
            "Stop and remove an installed trigger by id. Use it when a timer or "
            "watcher has done its job. Not for cancelling a running job - use "
            "stop_task."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "trigger_id": {
                    "type": "string",
                    "description": (
                        "The id its start returned, or the one its message names"
                    ),
                },
            },
            "required": ["trigger_id"],
        }

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        trigger_id = (args.get("trigger_id") or "").strip()
        if not trigger_id:
            return ToolResult(error="trigger_id is required", exit_code=1)
        if not context or not context.agent:
            return ToolResult(error="Agent context required", exit_code=1)

        agent = context.agent
        remove = getattr(agent, "remove_trigger", None)
        if not callable(remove):
            return ToolResult(
                error="Agent does not support trigger removal", exit_code=1
            )
        try:
            removed = await remove(trigger_id)
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning(
                "delete_trigger failed",
                trigger_id=trigger_id,
                error=str(exc),
                exc_info=True,
            )
            return ToolResult(error=f"Failed to remove trigger: {exc}", exit_code=1)
        if not removed:
            return ToolResult(
                error=f"Trigger not found: {trigger_id}. {_there(agent)}",
                exit_code=1,
            )
        logger.info("Trigger removed", trigger_id=trigger_id)
        return ToolResult(
            output=f"Removed trigger: {trigger_id}",
            exit_code=0,
        )
