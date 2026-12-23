"""What the notes tell their creature beside its messages."""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.core.compact.window import request_tokens
from kohakuterrarium.core.conversation.slips import placed_slips
from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.core.memory.model import (
    FORMER_TOOL_NAME,
    TOOL_NAME,
    NoteChange,
)
from kohakuterrarium.core.memory.render import (
    PLAIN,
    author_name,
    block_budget,
    first_line,
    render_block,
)
from kohakuterrarium.core.memory.store import Notes, notes_of
from kohakuterrarium.core.slips.model import Slip

NOTES_SOURCE = "memory"
BLOCK_KEY = "block"
REMINDER_KEY = "reminder"
_CHANGE_KEY = "change:session:"

# The reminder comes at this part of the size at which compaction starts.
REMIND_AT = 0.8
REMINDER = (
    "[Much of the context is used, and it will be summarized before it is full. A "
    "summary loses exact values, wording and open points. Write what you still need "
    "into your memory now, unless it is there already, then go on with your task.]"
)


def slip_changes(agent: Any, slip: Slip) -> list[NoteChange]:
    """The changes of notes that ``slip`` shows in full."""
    return notes_of(agent).by_ids(slip.meta.get("changes") or ())


def block_slip(agent: Any) -> Slip | None:
    """All notes for a creature whose context no longer holds them."""
    notes = notes_of(agent)
    if notes is None:
        return None
    text, whole = render_block(notes.current().values(), _budget(agent), PLAIN)
    if not text:
        return None
    meta = {"changes": [change.id for change in whole]}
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
    slips = []
    begins = all(message.role != "assistant" for message in messages)
    if begins and BLOCK_KEY not in keys and (block := block_slip(agent)):
        slips.append(block)
        known.append(block)
    told = {i for slip in known for i in slip.meta.get("changes") or ()}
    told |= {slip.meta["told"] for slip in known if slip.meta.get("told")}
    if BLOCK_KEY not in {slip.key for slip in slips}:
        slips += [
            _change_slip(change, _budget(agent))
            for change in notes.unseen()
            if change.id not in told
        ]
    if REMINDER_KEY not in keys and _nearly_full(agent, notes):
        slips.append(Slip(REMINDER, NOTES_SOURCE, REMINDER_KEY))
    return slips


def _budget(agent: Any) -> int:
    config = getattr(getattr(agent, "compact_manager", None), "config", None)
    return block_budget(getattr(config, "max_tokens", 0) or 0)


def _change_slip(change: NoteChange, budget: int) -> Slip:
    who = author_name(change.by)
    head = f"[{who[:1].upper()}{who[1:]} changed your memory."
    meta: dict[str, Any] = {"name": change.name, "where": "session"}
    key = f"{_CHANGE_KEY}{change.name}"
    if change.text is None:
        text = f"{head} The note '{change.name}' is deleted.]"
        return Slip(text, NOTES_SOURCE, key, meta={**meta, "changes": [change.id]})
    if text_tokens(change.text) <= budget:
        text = (
            f"{head} '{change.name}' now says:]\n" f"{change.text}\n[End of the note]"
        )
        return Slip(text, NOTES_SOURCE, key, meta={**meta, "changes": [change.id]})
    text = (
        f"{head} '{change.name}' now has {len(change.text)} characters and "
        f"begins: {first_line(change.text)}\n"
        "Read the note before you rely on it.]"
    )
    return Slip(text, NOTES_SOURCE, key, meta={**meta, "told": change.id})


def _nearly_full(agent: Any, notes: Notes) -> bool:
    """Whether a compaction is near for a creature that can write notes."""
    config = getattr(getattr(agent, "compact_manager", None), "config", None)
    if config is None or not config.enabled or not config.max_tokens:
        return False
    if not any(agent.registry.get_tool(n) for n in (TOOL_NAME, FORMER_TOOL_NAME)):
        return False
    limit = config.max_tokens * config.threshold * REMIND_AT
    return request_tokens(agent.controller) >= limit
