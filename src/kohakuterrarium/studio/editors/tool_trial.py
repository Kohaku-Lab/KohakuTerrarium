"""Call a tool of the workspace once, as a creature in a folder would."""

import asyncio
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.studio.editors.module_check import check_module
from kohakuterrarium.studio.editors.workspace.wiring import module_wiring


def try_tool(ws: Any, name: str, args: dict[str, Any], folder: Path) -> dict:
    """``{ok, output, error, line, seconds}`` of one call of the saved tool ``name``.

    ``line`` is where the file has a mistake, when it is known. Runs the tool in an
    event loop of its own: call it from a thread.
    """
    checked = check_module(ws, "tools", name)
    if not checked["ok"]:
        error = checked["errors"][0]
        return _answer(error=error["message"], line=error.get("line"))
    path = ws._find_module_file("tools", name).resolve()
    entry = module_wiring(ws, "tools", name)["entry"]
    tool = ModuleLoader().load_instance(str(path), entry["class"])
    context = ToolContext(agent_name="studio", session=None, working_dir=folder)
    began = time.monotonic()
    result = asyncio.run(tool.execute(args, context))
    return _answer(
        output=result.get_text_output(),
        error=result.error or "",
        line=(result.metadata or {}).get("mistake_line"),
        seconds=round(time.monotonic() - began, 2),
    )


def _answer(
    output: str = "", error: str = "", line: int | None = None, seconds: float = 0
) -> dict:
    return {
        "ok": not error,
        "output": output,
        "error": error,
        "line": line,
        "seconds": seconds,
    }


__all__ = ["try_tool"]
