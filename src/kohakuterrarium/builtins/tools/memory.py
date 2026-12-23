"""The creature's memory: named notes."""

from typing import Any

from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.core.memory.model import CREATURE, TOOL_NAME, subagent_author
from kohakuterrarium.core.memory.render import author_name, list_lines
from kohakuterrarium.core.memory.store import NoteConflict
from kohakuterrarium.core.scratchpad import Scratchpad
from kohakuterrarium.core.session import get_scratchpad
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.utils.secrets import MASKED


def scratchpad_of(context: ToolContext | None) -> Scratchpad:
    """The session state a call works on."""
    if context is not None and context.session is not None:
        return context.session.scratchpad
    return get_scratchpad()


def caller(context: ToolContext | None) -> str:
    """Who a change made by this call is attributed to."""
    if context is not None and context.subagent:
        return subagent_author(context.subagent)
    return CREATURE


def conflict_result(conflict: NoteConflict) -> ToolResult:
    """Answer a write over a change the creature has not seen."""
    note = conflict.current
    who = author_name(note.by) or "you"
    return ToolResult(
        error=(
            f"Not saved: {who} changed note '{note.name}' after you last saw it. "
            f"It says now:\n{note.text}"
        )
    )


@register_builtin("memory")
class MemoryTool(BaseTool):
    """Write, edit, read and delete notes that outlive a context summary."""

    changes_nothing = True
    needs_context = True

    @property
    def tool_name(self) -> str:
        return TOOL_NAME

    @property
    def description(self) -> str:
        return (
            "Your memory: named notes that return word for word after older messages are "
            "summarized. Use it when a plan, finding or decision must not get lost."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        pad = scratchpad_of(context)
        by = caller(context)
        name = str(args.get("name") or "").strip()
        content = str(args.get("content") or "")
        try:
            match args.get("action"):
                case "write":
                    return _write(pad, name, content, by)
                case "edit":
                    note = pad.notes.edit(name, str(args.get("old") or ""), content, by)
                    return _saved(note.name, note.secret)
                case "read":
                    return _read(pad, name, by)
                case "delete":
                    found = pad.notes.delete(name, by)
                    text = f"Deleted note '{name}'" if found else _missing(name)
                    return ToolResult(output=text, exit_code=0)
                case action:
                    return ToolResult(
                        error=f"Unknown action {action!r}. Use write, edit, read or delete"
                    )
        except NoteConflict as conflict:
            return conflict_result(conflict)
        except ValueError as e:
            return ToolResult(error=str(e))


def _write(pad: Scratchpad, name: str, content: str, by: str) -> ToolResult:
    if not content.strip():
        return ToolResult(error="content is empty. Use delete to remove a note")
    if pad.is_code_entry(name):
        pad.set(name, content)
        return _saved(name, "")
    note = pad.notes.write(name, content, by)
    return _saved(note.name, note.secret)


def _saved(name: str, secret: str) -> ToolResult:
    text = f"Saved note '{name}'"
    if secret == MASKED:
        text += ". A key in it was masked: note where the key is kept instead"
    return ToolResult(output=text, exit_code=0)


def _missing(name: str) -> str:
    return f"There is no note '{name}'"


def _read(pad: Scratchpad, name: str, by: str) -> ToolResult:
    if pad.is_code_entry(name):
        return ToolResult(output=str(pad.get(name)), exit_code=0)
    current = pad.notes.current()
    if not name:
        return ToolResult(
            output=list_lines(current.values()) or "(no notes)", exit_code=0
        )
    note = current.get(name)
    if note is None:
        listed = list_lines(current.values())
        return ToolResult(
            output=_missing(name) + (f". Notes:\n{listed}" if listed else ""),
            exit_code=0,
        )
    if by == CREATURE:
        pad.notes.mark_seen([note], pad.notes.now())
    return ToolResult(output=note.text, exit_code=0)
