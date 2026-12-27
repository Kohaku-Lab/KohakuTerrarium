"""Pictures, PDFs, sounds and videos of another place, opened here."""

import asyncio
import base64
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.message import FilePart, TextPart, changed
from kohakuterrarium.modules.tool.base import ToolResult


async def look_here(
    hands: Any, tool: Any, args: dict[str, Any], context: Any, there: str
) -> ToolResult:
    """Run ``read`` on a copy of the file ``there``, which counts as read there."""
    copy = await asyncio.to_thread(hands._copy, there, await hands.fetch(there))
    guard = getattr(context, "path_guard", None)
    if guard is not None:
        guard.allow_session_path(copy)
    result = await tool.execute({**args, "path": str(copy)}, context=context)
    if result.success:
        await hands.saw(there, context)
    named = str(args.get("path") or there)

    def of_there(text: str) -> str:
        return text.replace(str(copy), named)

    if isinstance(result.output, str):
        result.output = of_there(result.output)
    else:
        result.output = [
            await _carried(part, copy, of_there) for part in result.output or ()
        ]
    if result.error:
        result.error = of_there(result.error)
    return result


async def _carried(part: Any, copy: Path, of_there: Any) -> Any:
    """A part that needs no file of here any more."""
    if isinstance(part, TextPart):
        return TextPart(text=of_there(part.text))
    if isinstance(part, FilePart) and part.path == str(copy):
        data = await asyncio.to_thread(copy.read_bytes)
        return changed(
            part, path=None, data_base64=base64.b64encode(data).decode("ascii")
        )
    return part


__all__ = ["look_here"]
