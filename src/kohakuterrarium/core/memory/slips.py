"""What the notes tell their creature beside its messages."""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.core.compact.window import request_tokens
from kohakuterrarium.core.conversation.slips import placed_slips
from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.core.memory.compaction import all_of, shared_notes
from kohakuterrarium.core.memory.kept.notes import kept_of
from kohakuterrarium.core.memory.model import (
    CREATURE,
    FORMER_TOOL_NAME,
    KEPT,
    OUTSIDE,
    TEAM,
    TOOL_NAME,
    NoteChange,
    Pair,
)
from kohakuterrarium.core.memory.render import (
    AS_IT_STANDS,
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
from kohakuterrarium.core.memory.where import find_note, shared_places
from kohakuterrarium.core.slips.model import Slip

NOTES_SOURCE = "memory"
BLOCK_KEY = "block"
REMINDER_KEY = "reminder"
_ROUND = "compactions"  # in a reminder's meta: how many there were before it
_CHANGE_KEY = "change"
TEAM_KEY = "team"

# The reminder comes at this part of the size at which compaction starts.
REMIND_AT = 0.8
REMINDER = (
    "[This is from KT, not from the user. Much of the context is used, and it will be "
    "summarized before it is full. The summary tells what was done; it may lose exact "
    "values, wording, reasons and open points. Write those you still need into your "
    "memory now, unless they are there, and correct what is out of date in it. Then "
    "go on and answer what you were last asked.]"
)


def mark_slip(agent: Any, slip: Slip, pair: Pair | None) -> None:
    """Note what the creature has read, and heard of, with ``slip``."""
    if slip.source == NOTES_SOURCE:
        ids = [*(slip.meta.get("changes") or ()), *(slip.meta.get("told") or ())]
        notes_of(agent).mark_ids(ids, pair)


def block_slip(agent: Any) -> Slip | None:
    """All notes for a creature whose context no longer holds them."""
    text, meta = _block(agent, PLAIN)
    return Slip(text, NOTES_SOURCE, BLOCK_KEY, meta=meta) if text else None


def _reminder_slip(agent: Any, with_block: bool) -> Slip:
    """The reminder before a compaction, behind the notes it asks to correct."""
    text, meta = _block(agent, AS_IT_STANDS) if with_block else ("", {})
    text = f"{text}\n\n{REMINDER}" if text else REMINDER
    meta = {**meta, _ROUND: _compactions(agent)}
    return Slip(text, NOTES_SOURCE, REMINDER_KEY, meta=meta)


def _compactions(agent: Any) -> int:
    return getattr(getattr(agent, "compact_manager", None), "_compact_count", 0)


def _reminded(agent: Any, known: Iterable[Slip]) -> bool:
    """Whether a reminder came since the last compaction, which may have kept one."""
    done = _compactions(agent)
    return any(s.key == REMINDER_KEY and s.meta.get(_ROUND) == done for s in known)


def _block(agent: Any, head: str) -> tuple[str, dict[str, Any]]:
    """The notes under ``head``, and what the creature knows once it read them."""
    notes = notes_of(agent)
    if notes is None:
        return "", {}
    current, shared = list(notes.current().values()), shared_notes(agent)
    text, whole = render_block(current, _budget(agent), head, **shared)
    if not text:
        return "", {}
    named = [note for note in (*current, *all_of(shared)) if note not in whole]
    # A note that is not listed is gone: its deletion needs no slip of its own.
    gone = [change.id for change in notes.unseen() if change.text is None]
    ids = [*(note.id for note in whole), *gone]
    return text, {"changes": ids, "told": told_ids(named)}


def note_slips(agent: Any, waiting: Iterable[Slip] = ()) -> list[Slip]:
    """What to tell ``agent`` about its notes with the request it makes now."""
    notes = notes_of(agent)
    if notes is None:
        return []
    messages = agent.controller.conversation.get_messages()
    known = [slip for message in messages for slip in placed_slips(message.metadata)]
    known = [slip for slip in (*known, *waiting) if slip.source == NOTES_SOURCE]
    keys = {slip.key for slip in known}
    slips: list[Slip] = []
    begins = all(message.role != "assistant" for message in messages)
    if begins and BLOCK_KEY not in keys and (block := block_slip(agent)):
        slips.append(block)
        known.append(block)
    has_block = BLOCK_KEY in {slip.key for slip in (*slips, *waiting)}
    if not has_block:
        slips += _change_slips(agent, notes)
        if (team := team_of(agent)) and (news := _team_slip(team, notes)):
            slips.append(news)
    if not _reminded(agent, known) and _nearly_full(agent, notes):
        slips.append(_reminder_slip(agent, with_block=not has_block))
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
            slips.append(_moved_slip(change, head, other.where))
        else:
            slips.append(_change_slip(change, head, [change.id], budget))
    for change in kept.unseen() if kept is not None else ():
        if not notes.was_told(change):
            # A new note of another session is only named, a changed one is shown.
            other = change.by.startswith(f"{CREATURE}:") and not kept.knows(change.name)
            ids, size = kept.ids(change), 0 if other else budget
            slips.append(_change_slip(change, _head(change, notes), ids, size))
    return slips


def _team_slip(team: TeamNotes, notes: Notes) -> Slip | None:
    """One line that names the team notes others changed, without their texts."""
    news = [change for change in team.unseen() if not notes.was_told(change)]
    if not news:
        return None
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


def _moved_slip(change: NoteChange, head: str, place: str) -> Slip:
    """A note of the session is gone while a team or kept one of that name is there."""
    who = "your team has" if place == TEAM else "later sessions have"
    text = (
        f"{head} Of '{change.name}' there is now only the {place} note, which {who} "
        "too.]"
    )
    key = f"{_CHANGE_KEY}:{change.where}:{change.name}"
    meta = {"name": change.name, "where": place, "changes": [change.id]}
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


def _nearly_full(agent: Any, notes: Notes) -> bool:
    """Whether a compaction is near for a creature that can write notes."""
    config = getattr(getattr(agent, "compact_manager", None), "config", None)
    if config is None or not config.enabled or not config.max_tokens:
        return False
    if not any(agent.registry.get_tool(n) for n in (TOOL_NAME, FORMER_TOOL_NAME)):
        return False
    limit = config.max_tokens * config.threshold * REMIND_AT
    return request_tokens(agent.controller) >= limit
