"""Modify JSON documents through dot-path expressions."""

import json
from typing import Any

import aiofiles

from kohakuterrarium.builtins.tools.files.edit import update_edit_read_state
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolResult,
    resolve_tool_path,
)
from kohakuterrarium.utils.file.guard import check_read_before_write
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _split_path(path: str) -> list[str | int]:
    """Split a dot-path into components, handling array indices."""
    parts: list[str | int] = []
    for segment in path.split("."):
        if not segment:
            continue
        if "[" in segment:
            key, rest = segment.split("[", 1)
            if key:
                parts.append(key)
            idx = rest.rstrip("]")
            parts.append(int(idx))
        else:
            parts.append(segment)
    return parts


def _set_path(data: Any, query: str, value: Any) -> Any:
    """Set a value at a dot path, creating missing object parents."""
    if not query or query == ".":
        return value

    path = query.lstrip(".")
    parts = _split_path(path)

    current = data
    for part in parts[:-1]:
        if isinstance(part, int):
            current = current[part]
        else:
            if part not in current:
                current[part] = {}
            current = current[part]

    last = parts[-1]
    if isinstance(last, int):
        current[last] = value
    else:
        current[last] = value

    return data


class JsonWriteTool(BaseTool):
    """Modify JSON files with path expressions."""

    needs_context = True
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "The JSON file"},
            "query": {
                "type": "string",
                "description": "The place to set, such as users[0].name",
            },
            "value": {
                "type": "string",
                "description": "The new value as JSON; other text is stored as text",
            },
        },
        "required": ["path", "query", "value"],
    }

    @property
    def tool_name(self) -> str:
        return "json_write"

    @property
    def description(self) -> str:
        return "Set one value in a JSON file. Use it to change a single place."

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        """Write/modify a JSON file."""
        context = kwargs.get("context")
        path = args.get("path", "")
        query = args.get("query", ".")
        value_str = args.get("value", "")

        if not path:
            return ToolResult(error="Path is required")
        if not value_str:
            return ToolResult(error="Value is required")

        # Non-JSON input remains a string rather than being rejected.
        try:
            value = json.loads(value_str)
        except json.JSONDecodeError:
            value = value_str

        file_path = resolve_tool_path(path, context)
        if context and context.path_guard:
            msg = context.path_guard.check(str(file_path))
            if msg:
                return ToolResult(error=msg)

        # Like `write`, this replaces the whole file, so the model must have read it.
        reads = context.file_read_state if context else None
        if refusal := check_read_before_write(reads, str(file_path)):
            return ToolResult(error=refusal)

        if file_path.exists():
            try:
                async with aiofiles.open(file_path, encoding="utf-8") as f:
                    content = await f.read()
                data = json.loads(content)
            except json.JSONDecodeError as e:
                return ToolResult(error=f"Invalid existing JSON: {e}")
            except PermissionError:
                return ToolResult(error=f"Permission denied: {path}")
            except Exception as e:
                logger.error("JSON read failed", error=str(e))
                return ToolResult(error=str(e))
        else:
            file_path.parent.mkdir(parents=True, exist_ok=True)
            data = {}

        try:
            data = _set_path(data, query, value)
        except (KeyError, IndexError, TypeError) as e:
            return ToolResult(error=f"Failed to set path: {e}")

        try:
            output_str = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
            async with aiofiles.open(file_path, mode="w", encoding="utf-8") as f:
                await f.write(output_str)
        except PermissionError:
            return ToolResult(error=f"Permission denied: {path}")
        except Exception as e:
            logger.error("JSON write failed", error=str(e))
            return ToolResult(error=f"Failed to write: {e}")

        update_edit_read_state(file_path, context)
        logger.debug("JSON file written", file_path=str(file_path), query=query)
        return ToolResult(
            output=f"Updated {path} at '{query}'",
            exit_code=0,
        )
