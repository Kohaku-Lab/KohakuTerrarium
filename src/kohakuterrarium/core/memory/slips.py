"""What the notes tell their creature beside its messages."""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.core.conversation.slips import placed_slips
from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.core.memory.compaction import all_of, shared_notes
from kohakuterrarium.core.memory.kept.notes import kept_of
from kohakuterrarium.core.memory.model import (
    CREATURE,
    KEPT,
    OUTSIDE,
    SESSION,
    TEAM,
    TOOL_NAME,
    NoteChange,
    Pair,
)
from kohakuterrarium.core.memory.render import (
    MAX_NAMED,
    PLAIN,
    author_name,
    block_budget,
    first_line,
    render_block,
)
from kohakuterrarium.core.memory.store import Notes, notes_of, told_ids
from kohakuterrarium.core.memory.team.board import team_of
from kohakuterrarium.core.memory.team.notes import TeamNotes
from kohakuterrarium.core.memory.steps import left_behind, step_id
from kohakuterrarium.core.memory.where import find_note, shared_places
from kohakuterrarium.core.slips.model import Slip

NOTES_SOURCE = "memory"
BLOCK_KEY = "block"
_CHANGE_KEY = "change"
TEAM_KEY = "team"
STEPS_KEY = "steps"


def mark_slip(agent: Any, slip: Slip, pair: Pair | None) -> None:
    """Note what the creature has read, and heard of, with ``slip``."""
    if slip.source == NOTES_SOURCE:
        ids = [*(slip.meta.get("changes") or ()), *(slip.meta.get("told") or ())]
        notes_of(agent).mark_ids(ids, pair)


def start_notes(agent: Any) -> tuple[list[NoteChange], list[NoteChange]]:
    """All notes of ``agent``, and those that fit whole into the block with them."""
    notes = notes_of(agent)
    if notes is None:
        return [], []
    current, shared = list(notes.current().values()), shared_notes(agent)
    whole = render_block(current, _budget(agent), PLAIN, **shared)[1]
    return [*current, *all_of(shared)], whole


def block_slip(agent: Any) -> Slip | None:
    """All notes for a creature whose context no longer holds them."""
    notes = notes_of(agent)
    if notes is None:
        return None
    current, shared = list(notes.current().values()), shared_notes(agent)
    text, whole = render_block(current, _budget(agent), PLAIN, **shared)
    if not text:
        return None
    named = [note for note in (*current, *all_of(shared)) if note not in whole]
    # A note that is not listed is gone: its deletion needs no slip of its own.
    gone = [change.id for change in notes.unseen() if change.text is None]
    meta = {"changes": [*(note.id for note in whole), *gone], "told": told_ids(named)}
    return Slip(text, NOTES_SOURCE, BLOCK_KEY, meta=meta)


def note_slips(agent: Any, waiting: Iterable[Slip] = ()) -> list[Slip]:
    """What to tell ``agent`` about its notes with the request it makes now."""
    notes = notes_of(agent)
    if notes is None:
        return []
    messages = agent.controller.conversation.get_messages()
    known = [slip for message in messages for slip in placed_slips(message.metadata)]
    keys = {s.key for s in (*known, *waiting) if s.source == NOTES_SOURCE}
    slips: list[Slip] = []
    begins = all(message.role != "assistant" for message in messages)
    if begins and BLOCK_KEY not in keys and (block := block_slip(agent)):
        slips.append(block)
    has_block = BLOCK_KEY in {slip.key for slip in (*slips, *waiting)}
    if not has_block:
        slips += _change_slips(agent, notes)
        if (team := team_of(agent)) is not None:
            slips += _team_slips(team, notes)
        if (steps := _steps_slip(agent, notes)) is not None:
            slips.append(steps)
    return slips


def _budget(agent: Any) -> int:
    config = getattr(getattr(agent, "compact_manager", None), "config", None)
    return block_budget(getattr(config, "max_tokens", 0) or 0)


def _change_slips(agent: Any, notes: Notes) -> list[Slip]:
    """One slip for each change the creature neither read nor heard of."""
    budget, kept, slips = _budget(agent), kept_of(agent), []
    for change in notes.unseen():
        if notes.was_told(change):
            continue
        head = _head(change, notes)
        other = find_note(notes, shared_places(agent), change.name)
        if change.text is None and other is not None:
            slips.append(_moved_slip(change, head, other.where, [change.id]))
        else:
            slips.append(_change_slip(change, head, [change.id], budget))
    for change in kept.unseen() if kept is not None else ():
        if change.text is None and notes.get(change.name) is not None:
            head, ids = _head(change, notes), kept.ids(change)
            slips.append(_moved_slip(change, head, SESSION, ids))
        elif not notes.was_told(change):
            # A new note of another session is only named, a changed one is shown.
            other = change.by.startswith(f"{CREATURE}:") and not kept.knows(change.name)
            ids, size = kept.ids(change), 0 if other else budget
            slips.append(_change_slip(change, _head(change, notes), ids, size))
    return slips


def _steps_slip(agent: Any, notes: Notes) -> Slip | None:
    """Names once the steps of plans that are open though the work went on."""
    if agent.registry.get_tool(TOOL_NAME) is None:
        return None
    lines, told = [], []
    for note in (*notes.current().values(), *all_of(shared_notes(agent))):
        if not notes.has_seen(note):
            continue
        steps = [(step_id(note, step), step) for step in left_behind(notes, note)]
        new = [(mark, step) for mark, step in steps if not notes.has_read(mark)]
        told += [mark for mark, _ in new]
        lines += [f"- '{note.name}': [ ] {first_line(step.words)}" for _, step in new]
    if not lines:
        return None
    text = (
        "[Steps still open in your notes, though the work has gone on since:\n"
        + "\n".join(lines)
        + "\nTick with `edit` what is done and leave what is not. This is said once.]"
    )
    return Slip(text, NOTES_SOURCE, STEPS_KEY, meta={"told": told})


def _team_slips(team: TeamNotes, notes: Notes) -> list[Slip]:
    """One for each team note that moved into the session, one line for the others."""
    slips, news = [], []
    for change in team.unseen():
        if change.text is None and notes.get(change.name) is not None:
            head, ids = _head(change, notes), team.ids(change)
            slips.append(_moved_slip(change, head, SESSION, ids))
        elif not notes.was_told(change):
            news.append(change)
    return [*slips, *([_team_slip(team, news)] if news else ())]


def _team_slip(team: TeamNotes, news: list[NoteChange]) -> Slip:
    """One line that names the team notes others changed, without their texts."""
    parts = []
    for change in news:
        if former := team.former_name(change):
            parts.append(f"'{change.name}' (was '{former}')")
            continue
        done = "deleted" if change.text is None else "written"
        by = f" by {who}" if (who := author_name(change.by)) else ""
        parts.append(f"'{change.name}' {done}{by}")
    more = len(parts) - MAX_NAMED
    named = ", ".join(parts[:MAX_NAMED]) + (f" and {more} more" if more > 0 else "")
    gone = [i for change in news if change.text is None for i in team.ids(change)]
    told = told_ids(change for change in news if change.text is not None)
    text = f"[Your team's notes changed: {named}. Read a note before you rely on it.]"
    return Slip(text, NOTES_SOURCE, TEAM_KEY, meta={"changes": gone, "told": told})


def _head(change: NoteChange, notes: Notes) -> str:
    """Who changed the memory, as the slip begins."""
    if change.where == KEPT and change.text is None and change.by == OUTSIDE:
        return "[Your memory changed."
    if change.where == KEPT and change.by.startswith(f"{CREATURE}:"):
        replaced = notes.was_read(change.id)
        who = "an answer that was replaced" if replaced else "another session"
    else:
        who = author_name(change.by)
    return f"[{who[:1].upper()}{who[1:]} changed your memory."


def _moved_slip(change: NoteChange, head: str, place: str, ids: list[str]) -> Slip:
    """A note is gone in one place while there is one of that name in another."""
    if place == SESSION:
        only = "your own note of this session"
    else:
        who = "your team has" if place == TEAM else "later sessions have"
        only = f"the {place} note, which {who} too"
    text = f"{head} Of '{change.name}' there is now only {only}.]"
    key = f"{_CHANGE_KEY}:{change.where}:{change.name}"
    meta = {"name": change.name, "where": place, "changes": ids}
    return Slip(text, NOTES_SOURCE, key, meta=meta)


def _change_slip(change: NoteChange, head: str, ids: list[str], budget: int) -> Slip:
    meta: dict[str, Any] = {"name": change.name, "where": change.where}
    key = f"{_CHANGE_KEY}:{change.where}:{change.name}"
    kept = change.where == KEPT
    if change.text is None:
        note = "kept note" if kept else "note"
        text = f"{head} The {note} '{change.name}' is deleted.]"
        return Slip(text, NOTES_SOURCE, key, meta={**meta, "changes": ids})
    subject = f"The kept note '{change.name}'" if kept else f"'{change.name}'"
    if text_tokens(change.text) <= budget:
        text = f"{head} {subject} now says:]\n{change.text}\n[End of the note]"
        return Slip(text, NOTES_SOURCE, key, meta={**meta, "changes": ids})
    text = (
        f"{head} {subject} now has {len(change.text)} characters and "
        f"begins: {first_line(change.text)}\n"
        "Read the note before you rely on it.]"
    )
    return Slip(text, NOTES_SOURCE, key, meta={**meta, "told": told_ids([change])})
