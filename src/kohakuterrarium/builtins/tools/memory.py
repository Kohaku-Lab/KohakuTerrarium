"""The creature's memory: notes of the session, of its team or kept for later."""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.core.memory.model import (
    CREATURE,
    KEPT,
    SESSION,
    TEAM,
    TOOL_NAME,
    NoteChange,
    subagent_author,
)
from kohakuterrarium.core.memory.render import author_name, list_lines
from kohakuterrarium.core.memory.shared import SharedNotes
from kohakuterrarium.core.memory.store import NoteConflict
from kohakuterrarium.core.memory.where import (
    find_note,
    move_to_shared,
    shared_places,
)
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
            f"Not saved: {who} changed {_label(note.name, note.where)} "
            "after you last saw it. "
            f"It says now:\n{note.text}"
        )
    )


# Why a place a model may name is not there.
_ABSENT = {
    KEPT: "There are no kept notes here",
    TEAM: "There is no team here",
}


@register_builtin("memory")
class MemoryTool(BaseTool):
    """Write, edit, read and delete notes that outlive a context summary."""

    changes_nothing = True
    needs_context = True
    # Whether there is a team to share a note with; the agent sets it.
    has_team: Callable[[], bool] | None = None

    def shape_parameters(self, params: dict[str, Any]) -> dict[str, Any]:
        """Offer the team as a place while the creature has one."""
        if self.has_team is None or not self.has_team():
            return params
        properties = params["properties"]
        where = {
            "type": "string",
            "enum": [SESSION, TEAM, KEPT],
            "description": f"team: your team has the note too. "
            f"{properties['where']['description']}",
        }
        return {**params, "properties": {**properties, "where": where}}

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
        shared = shared_places(context.agent) if context is not None else {}
        by = caller(context)
        name = str(args.get("name") or "").strip()
        content = str(args.get("content") or "")
        where = str(args.get("where") or "")
        if where not in ("", SESSION, *shared):
            offered = [p for p in shared if p != TEAM or shared[p].shared()]
            places = " or ".join((SESSION, *offered))
            if where in _ABSENT:
                return ToolResult(error=f"{_ABSENT[where]}. Use {places}")
            return ToolResult(error=f"Unknown place {where!r}. Use {places}")
        if KEPT in shared:
            await shared[KEPT].refresh()
        note = find_note(pad.notes, shared, name, where)
        place = where or (note.where if note is not None else SESSION)
        others = shared.get(place)
        try:
            match args.get("action"):
                case "write" if not content.strip():
                    return ToolResult(
                        error="content is empty. Use delete to remove a note"
                    )
                case "write" if others is not None:
                    return _saved(
                        await move_to_shared(pad.notes, others, name, content, by)
                    )
                case "write":
                    return _write(pad, name, content, by)
                case "edit":
                    old = str(args.get("old") or "")
                    if others is not None:
                        return _saved(await others.edit(name, old, content, by))
                    return _saved(pad.notes.edit(name, old, content, by))
                case "read":
                    return _read(pad, shared, name, note, by, where)
                case "delete":
                    found = (
                        await others.delete(name, by)
                        if others is not None
                        else pad.notes.delete(name, by)
                    )
                    text = f"Deleted {_label(name, place)}" if found else _missing(name)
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


def _label(name: str, place: str = SESSION) -> str:
    return f"note '{name}'" if place == SESSION else f"{place} note '{name}'"


def _saved(note: NoteChange) -> ToolResult:
    text = f"Saved {_label(note.name, note.where)}"
    if note.secret == MASKED:
        text += ". A key in it was masked: note where the key is kept instead"
    return ToolResult(output=text, exit_code=0)


def _missing(name: str) -> str:
    return f"There is no note '{name}'"


def _read(
    pad: Scratchpad,
    shared: dict[str, SharedNotes],
    name: str,
    note: NoteChange | None,
    by: str,
    where: str,
) -> ToolResult:
    if pad.is_code_entry(name) and where in ("", SESSION):
        return ToolResult(output=str(pad.get(name)), exit_code=0)
    if note is None:
        places = [shared[p] for p in reversed(shared) if where in ("", p)]
        shown = [note for place in places for note in place.current().values()]
        if where in ("", SESSION):
            shown += pad.notes.current().values()
        listed = list_lines(shown)
        if not name:
            return ToolResult(output=listed or "(no notes)", exit_code=0)
        return ToolResult(
            output=_missing(name) + (f". Notes:\n{listed}" if listed else ""),
            exit_code=0,
        )
    if note.where != SESSION:
        shared[note.where].mark_read(note, by)
    elif by == CREATURE:
        pad.notes.mark_seen([note], pad.notes.now())
    return ToolResult(output=note.text, exit_code=0)
