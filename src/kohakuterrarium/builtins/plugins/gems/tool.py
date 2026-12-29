"""The tools of a Gem; each one hands its arguments to the desk of the host."""

from typing import Any

from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)


class GemTool(BaseTool):
    """One operation of the whole KT, as :data:`.specs.TOOL_SPECS` describes it."""

    works = "off"
    needs_context = True

    def __init__(self, plugin: Any, spec: dict[str, Any]) -> None:
        super().__init__()
        self._plugin = plugin
        self._spec = spec
        self.changes_nothing = spec["name"] == "kt_look"

    @property
    def tool_name(self) -> str:
        return self._spec["name"]

    @property
    def description(self) -> str:
        return self._spec["description"]

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict[str, Any]:
        return self._spec["parameters"]

    def touches(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> list[tuple[str, Any]]:
        files = args.get("files") or ()
        return [("read", one) for one in ([files] if isinstance(files, str) else files)]

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        desk = self._plugin.desk()
        if desk is None:
            return ToolResult(
                error="This creature is not a Gems of a running KT server"
            )
        # The text formats add the body of a call under this name.
        given = {key: value for key, value in (args or {}).items() if key != "content"}
        outcome = await desk.call(self.tool_name, given, context)
        if outcome.failed:
            return ToolResult(error=outcome.text, exit_code=1)
        return ToolResult(output=outcome.text, exit_code=0)


__all__ = ["GemTool"]
