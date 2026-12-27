"""The tool of the lesson about background work: it takes a minute and changes nothing."""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.demo.script import CHECK_DONE, CHECK_TOOL
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)


class PracticeCheck(BaseTool):
    """Reads the practice files again and again for a minute."""

    works = "off"
    needs_context = True
    changes_nothing = True
    supports_background = True
    seconds = 60

    @property
    def tool_name(self) -> str:
        return CHECK_TOOL

    @property
    def description(self) -> str:
        return (
            "Check the files of this folder for a minute; use it when the user asks "
            "for the long check, with run_in_background"
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict[str, Any]:
        return {"type": "object", "properties": {}}

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        folder = Path(context.working_dir) if context else Path.cwd()
        for _ in range(self.seconds):
            await asyncio.to_thread(_files, folder)
            await asyncio.sleep(1)
        names = await asyncio.to_thread(_files, folder)
        return ToolResult(output=f"{CHECK_DONE}\n" + "\n".join(names), exit_code=0)


def _files(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir() if path.is_file())


__all__ = ["PracticeCheck"]
