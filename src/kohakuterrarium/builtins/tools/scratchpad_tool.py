"""The memory tool under its former name and arguments."""

from typing import Any

from kohakuterrarium.builtins.tools.memory import (
    caller,
    conflict_result,
    scratchpad_of,
)
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.core.memory.model import CREATURE
from kohakuterrarium.core.memory.store import NoteConflict
from kohakuterrarium.core.scratchpad import is_reserved_scratchpad_key
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)


@register_builtin("scratchpad")
class ScratchpadTool(BaseTool):
    """Notes by key, for configurations that list ``scratchpad``."""

    works = "here"
    changes_nothing = True
    needs_context = True

    @property
    def tool_name(self) -> str:
        return "scratchpad"

    @property
    def description(self) -> str:
        return (
            "Read or write session working memory as key-value pairs. Use it to keep "
            "plans, findings and progress notes across turns."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        """Apply one scratchpad operation to the current session."""
        action = args.get("action", "get")
        key = args.get("key", "")
        value = args.get("value", "")

        scratchpad = scratchpad_of(context)
        by = caller(context)

        if key and is_reserved_scratchpad_key(key):
            return ToolResult(
                error="Keys of the form __name__ are kept for the framework"
            )
        if action in ("set", "get", "delete") and not key:
            return ToolResult(error=f"Key is required for {action} action")
        if action == "set" and "value" not in args:
            return ToolResult(error="Nothing was set: `value` is missing")

        try:
            match action:
                case "set":
                    scratchpad.set_as(key, str(value), by)
                    return ToolResult(output=f"Set '{key}'", exit_code=0)

                case "get":
                    result = scratchpad.get(key)
                    if result is None:
                        return ToolResult(output=f"Key '{key}' not found", exit_code=0)
                    note = scratchpad.notes.get(key)
                    if note is not None and by == CREATURE:
                        scratchpad.notes.mark_seen([note], scratchpad.notes.now())
                    return ToolResult(output=str(result), exit_code=0)

                case "delete":
                    if scratchpad.delete(key, by):
                        return ToolResult(output=f"Deleted '{key}'", exit_code=0)
                    return ToolResult(output=f"Key '{key}' not found", exit_code=0)

                case "list":
                    keys = list(scratchpad.notes.current())
                    output = "\n".join(f"- {k}" for k in keys) or "(empty)"
                    return ToolResult(output=output, exit_code=0)

                case "clear":
                    scratchpad.notes.clear(by)
                    return ToolResult(output="Memory cleared", exit_code=0)

                case _:
                    return ToolResult(
                        error=f"Unknown action: {action}. "
                        "Use: get, set, delete, list, clear"
                    )
        except NoteConflict as conflict:
            return conflict_result(conflict)
        except ValueError as e:
            return ToolResult(error=str(e))
