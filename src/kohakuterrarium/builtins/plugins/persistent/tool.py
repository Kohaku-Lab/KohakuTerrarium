"""``wake_later``: the one-shot wake an agent in persistent mode schedules for itself."""

from typing import Any

from kohakuterrarium.builtins.plugins.persistent.hint import clock_time, duration
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)

TOOL_NAME = "wake_later"


class WakeLaterTool(BaseTool):
    """Schedule one wake for the calling agent through its persistent plugin."""

    works = "here"

    def __init__(self, scheduler: Any) -> None:
        super().__init__()
        self._scheduler = scheduler

    @property
    def tool_name(self) -> str:
        return TOOL_NAME

    @property
    def description(self) -> str:
        return (
            "Wake yourself once after a delay. Use it when work needs time before "
            "the next step: a build, a deploy, a long job, a rate limit."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "seconds": {
                    "type": "number",
                    "description": "Delay before the wake, in seconds.",
                },
                "note": {
                    "type": "string",
                    "description": "What to check or do when woken.",
                },
            },
            "required": ["seconds", "note"],
        }

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        try:
            seconds = float(args.get("seconds"))
        except (TypeError, ValueError):
            return ToolResult(error="seconds must be a number", exit_code=1)
        if not seconds > 0:
            return ToolResult(error="seconds must be greater than 0", exit_code=1)
        note = str(args.get("note") or "").strip()
        if not note:
            return ToolResult(error="note is required", exit_code=1)
        try:
            wake, pending = self._scheduler.schedule_wake(seconds, note)
        except RuntimeError as exc:
            return ToolResult(error=str(exc), exit_code=1)
        return ToolResult(
            output=(
                f"Wake scheduled for {clock_time(wake.due)} (in {duration(seconds)}). "
                f"{pending} wake(s) pending. End the turn when nothing else is left "
                "to do now."
            ),
            exit_code=0,
        )
