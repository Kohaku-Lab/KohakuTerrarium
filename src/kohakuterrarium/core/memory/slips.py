"""What the notes tell their creature beside its messages."""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.core.compact.window import request_tokens
from kohakuterrarium.core.conversation.slips import placed_slips
from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.core.memory.compaction import kept_notes
from kohakuterrarium.core.memory.kept.notes import kept_of
from kohakuterrarium.core.memory.model import (
    CREATURE,
    FORMER_TOOL_NAME,
    KEPT,
    OUTSIDE,
    TOOL_NAME,
    NoteChange,
    Pair,
)
from kohakuterrarium.core.memory.render import (
    PLAIN,
    author_name,
    block_budget,
    first_line,
    render_block,
)
from kohakuterrarium.core.memory.store import Notes, notes_of, told_ids
from kohakuterrarium.core.slips.model import Slip

NOTES_SOURCE = "memory"
BLOCK_KEY = "block"
REMINDER_KEY = "reminder"
_CHANGE_KEY = "change"

# The reminder comes at this part of the size at which compaction starts.
REMIND_AT = 0.8
REMINDER = (
    "[Much of the context is used, and it will be summarized before it is full. A "
    "summary loses exact values, wording and open points. Write what you still need "
    "into your memory now, unless it is there already, then go on with your task.]"
)


def mark_slip(agent: Any, slip: Slip, pair: Pair | None) -> None:
    """Note what the creature has read, and heard of, with ``slip``."""
    if slip.source == NOTES_SOURCE:
        ids = [*(slip.meta.get("changes") or ()), *(slip.meta.get("told") or ())]
        notes_of(agent).mark_ids(ids, pair)


def block_slip(agent: Any) -> Slip | None:
    """All notes for a creature whose context no longer holds them."""
    notes = notes_of(agent)
    if notes is None:
        return None
    current, kept = list(notes.current().values()), kept_notes(agent)
    text, whole = render_block(current, _budget(agent), PLAIN, kept)
    if not text:
        return None
    named = [note for note in (*current, *kept) if note not in whole]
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
    known = [slip for slip in (*known, *waiting) if slip.source == NOTES_SOURCE]
    keys = {slip.key for slip in known}
    slips: list[Slip] = []
    begins = all(message.role != "assistant" for message in messages)
    if begins and BLOCK_KEY not in keys and (block := block_slip(agent)):
        slips.append(block)
        known.append(block)
    if BLOCK_KEY not in {slip.key for slip in (*slips, *waiting)}:
        slips += _change_slips(agent, notes)
    if REMINDER_KEY not in keys and _nearly_full(agent, notes):
        slips.append(Slip(REMINDER, NOTES_SOURCE, REMINDER_KEY))
    return slips


def _budget(agent: Any) -> int:
    config = getattr(getattr(agent, "compact_manager", None), "config", None)
    return block_budget(getattr(config, "max_tokens", 0) or 0)


def _change_slips(agent: Any, notes: Notes) -> list[Slip]:
    """One slip for each change the creature neither read nor heard of."""
    budget, kept = _budget(agent), kept_of(agent)
    slips = [
        (
            _moved_slip(change, _head(change, notes))
            if change.text is None and kept is not None and kept.get(change.name)
            else _change_slip(change, _head(change, notes), [change.id], budget)
        )
        for change in notes.unseen()
        if not notes.was_told(change)
    ]
    for change in kept.unseen() if kept is not None else ():
        if not notes.was_told(change):
            # A new note of another session is only named, a changed one is shown.
            other = change.by.startswith(f"{CREATURE}:") and not kept.knows(change.name)
            ids, size = kept.ids(change), 0 if other else budget
            slips.append(_change_slip(change, _head(change, notes), ids, size))
    return slips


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


def _moved_slip(change: NoteChange, head: str) -> Slip:
    """A note of the session is gone while a kept one of that name is there."""
    text = (
        f"{head} Of '{change.name}' there is now only the kept note, which later "
        "sessions have too.]"
    )
    key = f"{_CHANGE_KEY}:{change.where}:{change.name}"
    meta = {"name": change.name, "where": KEPT, "changes": [change.id]}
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
