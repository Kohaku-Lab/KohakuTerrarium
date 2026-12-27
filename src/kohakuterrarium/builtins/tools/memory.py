"""The creature's memory: notes of the session, of its team or kept for later."""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.core.memory.model import (
    CREATURE,
    KEPT,
    SESSION,
    TEAM,
    TOOL_NAME,
    NoteChange,
    subagent_author,
)
from kohakuterrarium.core.memory.related import out_of_date, related
from kohakuterrarium.core.memory.render import (
    BLOCK_TOKENS,
    author_name,
    date_of,
    excerpt,
    find_lines,
    list_lines,
    note_line,
    told_age,
)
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
    """Answer a change of a note whose text the creature has not seen."""
    note = conflict.current
    who, day = author_name(note.by) or "you", date_of(note)
    label, text = _label(note.name, note.where), excerpt(note.text or "")
    if conflict.was_read:
        said = f"{who} changed {label} after you last saw it. It says now"
    else:
        since = f" ({day})" if day and note.where != SESSION else ""
        said = f"you had not read {label}{since}, last changed by {who}. It says"
    return ToolResult(
        error=f"Not done: {said}:\n{text}\n[Call again if you still mean it.]"
    )


# Why a place a model may name is not there.
_ABSENT = {
    KEPT: "There are no kept notes here",
    TEAM: "There is no team here",
}
# How many notes that may be out of date are named after a change, or lines of them.
_DOUBTED = 3
_DOUBTED_LINES = 10


@register_builtin("memory")
class MemoryTool(BaseTool):
    """Write, edit, read and delete notes that outlive a context summary."""

    works = "here"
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
        old = (others or pad.notes).get(name)

        def saved(change: NoteChange) -> ToolResult:
            result = _saved(change, old, _all(pad, shared, ""))
            if change.where == SESSION and old is None:
                result.output += _beside(name, shared)
            return result

        try:
            match args.get("action"):
                case "write" if not content.strip():
                    return ToolResult(
                        error="content is empty. Use delete to remove a note"
                    )
                case "write" if others is not None:
                    return saved(
                        await move_to_shared(pad.notes, others, name, content, by)
                    )
                case "write" if pad.is_code_entry(name):
                    pad.set(name, content)
                    return ToolResult(output=f"Saved {_label(name)}", exit_code=0)
                case "write":
                    return saved(pad.notes.write(name, content, by))
                case "edit" if "content" not in args:
                    return ToolResult(
                        error="Nothing was changed: `content` is missing. Give the text "
                        'to put in place of `old`, or "" to delete it'
                    )
                case "edit":
                    part = str(args.get("old") or "")
                    if others is not None:
                        return saved(await others.edit(name, part, content, by))
                    return saved(pad.notes.edit(name, part, content, by))
                case "read" if words := str(args.get("find") or "").strip():
                    places = [note] if note else _all(pad, shared, where)
                    return ToolResult(
                        output=find_lines(places, words) or f"No note has {words!r}",
                        exit_code=0,
                    )
                case "read":
                    line = int(args.get("line") or 1)
                    return _read(pad, shared, name, note, by, where, line)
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


def _beside(name: str, shared: dict[str, SharedNotes]) -> str:
    """That a new note of the session stands beside a team or kept one of its name."""
    places = [place for place, others in shared.items() if others.get(name)]
    if not places:
        return ""
    which = " and ".join(_label(name, place) for place in places)
    return (
        f". The {which} stay{'s' if len(places) == 1 else ''} too: delete it with "
        f"`where: {places[0]}` if this session alone should have it"
    )


def _label(name: str, place: str = SESSION) -> str:
    return f"note '{name}'" if place == SESSION else f"{place} note '{name}'"


def _saved(
    note: NoteChange, old: NoteChange | None, notes: list[NoteChange]
) -> ToolResult:
    """Say what was saved in place of ``old``, and which ``notes`` it makes doubtful."""
    text = f"Saved {_label(note.name, note.where)}"
    if note.secret == MASKED:
        text += ". A key in it was masked: note where the key is kept instead"
    if text_tokens(note.text or "") > BLOCK_TOKENS:
        text += (
            f". It has {len(note.text)} characters, of which only the beginning comes "
            "back by itself: put what must be at hand into a short note"
        )
    return ToolResult(output=text + _doubts(note, old, notes), exit_code=0)


def _doubts(note: NoteChange, old: NoteChange | None, notes: list[NoteChange]) -> str:
    """The notes that ``note`` may have made out of date, a line for each."""
    if old is not None:
        still = out_of_date(old.text or "", note, notes)
        names = ", ".join(f"'{name}'" for name, _ in still)
        said = f"{names} still stand{'s' if len(still) == 1 else ''} in these"
        found = [find_lines(there, name).split("\n") for name, there in still]
        kept = dict.fromkeys(line for lines in found for line in lines)
        lines = "\n".join(list(kept)[:_DOUBTED_LINES])
    elif note.where != SESSION:
        others = [o for o in notes if o.where == note.where and o.name != note.name]
        said = "These are about the same"
        lines = "\n".join(note_line(o) for o in related(note, others)[:_DOUBTED])
    else:
        lines = ""
    if not lines:
        return ""
    return f". {said}; correct or delete what is out of date now:\n{lines}"


def _all(pad: Scratchpad, shared: dict[str, SharedNotes], where: str) -> list:
    """The notes in ``where``, or all of them, the session's own last."""
    places = [shared[p] for p in reversed(shared) if where in ("", p)]
    notes = [note for place in places for note in place.current().values()]
    if where in ("", SESSION):
        notes += pad.notes.current().values()
    return notes


def _missing(name: str) -> str:
    return f"There is no note '{name}'"


def _read(
    pad: Scratchpad,
    shared: dict[str, SharedNotes],
    name: str,
    note: NoteChange | None,
    by: str,
    where: str,
    line: int,
) -> ToolResult:
    if pad.is_code_entry(name) and where in ("", SESSION):
        return ToolResult(output=str(pad.get(name)), exit_code=0)
    if note is None:
        listed = list_lines(_all(pad, shared, where))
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
    age = pad.notes.age(note) if note.where == SESSION else None
    text, about = excerpt(note.text or "", line), told_age(note, age)
    return ToolResult(output=f"{text}\n{about}" if about else text, exit_code=0)
