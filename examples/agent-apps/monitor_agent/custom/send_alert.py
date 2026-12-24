"""The tool the monitor reports with: one POST to a webhook."""

from typing import Any

import httpx

from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class SendAlertTool(BaseTool):
    """Send a message to the address in the config."""

    parameters = {
        "type": "object",
        "properties": {
            "message": {
                "type": "string",
                "description": "What is wrong, since when, and what you found out",
            }
        },
        "required": ["message"],
    }

    def __init__(self, webhook_url: str = ""):
        super().__init__()
        self.webhook_url = webhook_url

    @property
    def tool_name(self) -> str:
        return "send_alert"

    @property
    def description(self) -> str:
        return (
            "Send an alert to the people on duty. Use it when the service becomes "
            "unhealthy and when it is healthy again."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        message = args.get("message", "").strip()
        if not message:
            return ToolResult(error="An alert needs a message")
        logger.warning("Alert", text=message)
        if not self.webhook_url:
            return ToolResult(output="Written into the log; no address is set.")
        async with httpx.AsyncClient(timeout=10.0) as client:
            answer = await client.post(
                self.webhook_url, json={"text": message, "source": "monitor_agent"}
            )
        if answer.is_error:
            return ToolResult(error=f"The webhook answered {answer.status_code}")
        return ToolResult(output="Sent.")
