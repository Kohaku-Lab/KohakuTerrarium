"""The creature's memory: named notes, of the session or kept for later ones."""

from typing import Any

from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.core.memory.kept.notes import KeptNotes, kept_of
from kohakuterrarium.core.memory.model import (
    CREATURE,
    KEPT,
    SESSION,
    TOOL_NAME,
    NoteChange,
    subagent_author,
)
from kohakuterrarium.core.memory.render import author_name, list_lines
from kohakuterrarium.core.memory.store import NoteConflict
from kohakuterrarium.core.memory.where import find_note, move_to_kept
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
            f"Not saved: {who} changed {_label(note.name, note.where == KEPT)} "
            "after you last saw it. "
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
        kept = kept_of(context.agent) if context is not None else None
        by = caller(context)
        name = str(args.get("name") or "").strip()
        content = str(args.get("content") or "")
        where = str(args.get("where") or "")
        if where not in ("", SESSION, KEPT):
            return ToolResult(error=f"Unknown place {where!r}. Use session or kept")
        if where == KEPT and kept is None:
            return ToolResult(error="There are no kept notes here. Use a file")
        if kept is not None:
            await kept.refresh()
        note = find_note(pad.notes, kept, name, where)
        in_kept = where == KEPT or (note is not None and note.where == KEPT)
        try:
            match args.get("action"):
                case "write" if not content.strip():
                    return ToolResult(
                        error="content is empty. Use delete to remove a note"
                    )
                case "write" if in_kept:
                    return _saved(
                        await move_to_kept(pad.notes, kept, name, content, by)
                    )
                case "write":
                    return _write(pad, name, content, by)
                case "edit":
                    old = str(args.get("old") or "")
                    if in_kept:
                        return _saved(await kept.edit(name, old, content, by))
                    return _saved(pad.notes.edit(name, old, content, by))
                case "read":
                    return _read(pad, kept, name, note, by, where)
                case "delete":
                    found = (
                        await kept.delete(name, by)
                        if in_kept
                        else pad.notes.delete(name, by)
                    )
                    text = (
                        f"Deleted {_label(name, in_kept)}" if found else _missing(name)
                    )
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
    if pad.is_code_entry(name):
        pad.set(name, content)
        return ToolResult(output=f"Saved {_label(name)}", exit_code=0)
    return _saved(pad.notes.write(name, content, by))


def _label(name: str, in_kept: bool = False) -> str:
    return f"kept note '{name}'" if in_kept else f"note '{name}'"


def _saved(note: NoteChange) -> ToolResult:
    text = f"Saved {_label(note.name, note.where == KEPT)}"
    if note.secret == MASKED:
        text += ". A key in it was masked: note where the key is kept instead"
    return ToolResult(output=text, exit_code=0)


def _missing(name: str) -> str:
    return f"There is no note '{name}'"


def _read(
    pad: Scratchpad,
    kept: KeptNotes | None,
    name: str,
    note: NoteChange | None,
    by: str,
    where: str,
) -> ToolResult:
    if pad.is_code_entry(name) and where != KEPT:
        return ToolResult(output=str(pad.get(name)), exit_code=0)
    if note is None:
        shown = list(kept.current().values()) if kept and where != SESSION else []
        if where != KEPT:
            shown += pad.notes.current().values()
        listed = list_lines(shown)
        if not name:
            return ToolResult(output=listed or "(no notes)", exit_code=0)
        return ToolResult(
            output=_missing(name) + (f". Notes:\n{listed}" if listed else ""),
            exit_code=0,
        )
    if note.where == KEPT:
        kept.mark_read(note, by)
    elif by == CREATURE:
        pad.notes.mark_seen([note], pad.notes.now())
    return ToolResult(output=note.text, exit_code=0)
