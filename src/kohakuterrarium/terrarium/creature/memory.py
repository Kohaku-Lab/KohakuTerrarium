"""A creature's memory as the user reads and changes it."""

import asyncio
from typing import Any

from kohakuterrarium.core.memory.ids import split_id
from kohakuterrarium.core.memory.kept.notes import kept_of
from kohakuterrarium.core.memory.model import (
    KEPT,
    SESSION,
    TEAM,
    USER,
    NoteChange,
    check_name,
)
from kohakuterrarium.core.memory.related import out_of_date
from kohakuterrarium.core.memory.store import NoteConflict
from kohakuterrarium.core.memory.team.board import team_of
from kohakuterrarium.core.memory.where import (
    move_to_session,
    move_to_shared,
    shared_places,
)
from kohakuterrarium.core.scratchpad import is_reserved_scratchpad_key
from kohakuterrarium.session.resume.memory import team_history
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How many deleted notes are named.
MAX_GONE = 20


def agent_scratchpad(agent: Any) -> dict[str, str]:
    return agent.scratchpad.to_dict()


def agent_patch_scratchpad(
    agent: Any,
    updates: dict[str, str | None],
) -> dict[str, str]:
    pad = agent.scratchpad
    for key, value in updates.items():
        if is_reserved_scratchpad_key(key):
            raise ValueError(f"Reserved scratchpad key: {key}")
        if value is None:
            pad.delete(key, USER)
        else:
            pad.set_as(key, value, USER)
    result = pad.to_dict()
    _save(agent)
    return result


def agent_memory(agent: Any) -> dict[str, Any]:
    """The notes of the live branch, the team and the kept ones, the newest first.

    ``kept`` tells whom the kept notes are shared with, where they lie and which
    files there are ``unread``; None when there are none. ``team`` says whether
    others would see a team note. A note with ``earlier`` said something else
    before, and ``gone`` names the deleted ones; :func:`agent_earlier` has the texts.
    """
    kept, team = kept_of(agent), team_of(agent)
    notes = _notes(agent)
    history = agent.scratchpad.notes.history()
    place = None
    if kept is not None and kept.place:
        place = {**kept.place.to_dict(), "unread": kept.unread()}

    def has_earlier(note: NoteChange) -> bool:
        if note.where == TEAM and team.board.was_changed(note.name):
            return True
        if note.where == KEPT and note.name in kept.past():
            return True
        texts = {change.text for change in history.get(note.name, ())}
        return bool(texts - {None, note.text})

    return {
        "notes": [{**note.to_dict(), "earlier": has_earlier(note)} for note in notes],
        "gone": _gone(agent, {note.name for note in notes}, history),
        "kept": place,
        "team": team is not None and team.shared(),
    }


def _notes(agent: Any) -> list[NoteChange]:
    """Every note: the session's own, the team's, the kept ones, the newest first."""
    notes = [*reversed(agent.scratchpad.notes.current().values())]
    for shared in shared_places(agent).values():
        notes += reversed(shared.current().values())
    return notes


def _gone(
    agent: Any, there: set[str], history: dict[str, list[NoteChange]]
) -> list[dict[str, Any]]:
    """The notes that were deleted and not moved, the last one first."""
    kept, team = kept_of(agent), team_of(agent)
    ends = [(c[-1].name, SESSION, c[-1].by, c[-1].at) for c in history.values()]
    if team is not None:
        ends += [(c.name, TEAM, c.by, c.at) for c in team.board.deleted()]
    if kept is not None:
        ends += [(n, KEPT, p.ended_by, p.ended) for n, p in kept.past().items()]
    rows: dict[str, dict[str, Any]] = {}
    for name, where, by, at in sorted(ends, key=lambda end: end[3], reverse=True):
        if name not in there:
            rows.setdefault(name, {"name": name, "where": where, "by": by, "at": at})
    return list(rows.values())[:MAX_GONE]


async def agent_earlier(
    agent: Any, name: str, where: str = SESSION
) -> list[dict[str, Any]]:
    """What a note said before it was changed, moved or deleted, the newest first."""
    changes = list(agent.scratchpad.notes.history().get(name, ()))
    kept, store = kept_of(agent), getattr(agent, "session_store", None)
    if where == KEPT and kept is not None and name in (past := kept.past()):
        changes += past[name].texts
    if where == TEAM and store is not None:
        changes += await asyncio.to_thread(team_history, store, name)
    place = shared_places(agent).get(where)
    now = (place or agent.scratchpad.notes).get(name)
    seen = {None, now.text if now is not None else None}
    rows = []
    for change in sorted(changes, key=lambda change: change.at, reverse=True):
        if change.text not in seen:
            seen.add(change.text)
            rows.append(change.to_dict())
    return rows


async def read_memory(agent: Any) -> dict[str, Any]:
    """:func:`agent_memory` with the kept notes as they are on disk now.

    ``former`` in ``kept`` has the projects whose folder is gone and whose notes
    may be meant for this one, while this one has none.
    """
    if (kept := kept_of(agent)) is None:
        return agent_memory(agent)
    await kept.refresh()
    memory = agent_memory(agent)
    if memory["kept"]:
        memory["kept"]["former"] = [one.to_dict() for one in await kept.former()]
    return memory


async def agent_take_memory_over(agent: Any, folder: str) -> dict[str, Any]:
    """Go on with the kept notes of the project that lay in ``folder``."""
    kept = kept_of(agent)
    if kept is None:
        raise ValueError("The memory of this creature is off")
    await kept.refresh()
    if not await kept.take_over(folder):
        raise ValueError(f"No kept notes of a project that was at {folder}")
    return await read_memory(agent)


async def agent_change_memory(
    agent: Any,
    name: str,
    text: str | None,
    base: str | None = None,
    where: str = SESSION,
) -> dict[str, Any]:
    """Save a note for the user, or delete it without ``text``.

    ``base`` is the change the user edited, empty for a new note. When the note
    has changed since, nothing is saved and ``conflict`` holds what it says now.
    A session note saved as ``kept`` or ``team`` moves there, and one of these saved
    as ``session``, with its change as ``base``, into this session. ``stale`` names
    the other notes that still say what the new text replaced.
    """
    if where not in (SESSION, TEAM, KEPT):
        raise ValueError(f"Unknown place for a note: {where}")
    places = shared_places(agent)
    shared = places.get(where)
    # Where a note that moves into the session is now.
    leaves = places.get(split_id(base or "")[0]) if where == SESSION else None
    if where != SESSION and shared is None:
        raise ValueError("The memory of this creature is off")
    pad = agent.scratchpad
    name = check_name(name)
    if where == SESSION and pad.is_code_entry(name):
        raise ValueError(f"A plugin keeps its own data under the name '{name}'")
    conflict, stale = None, []
    before = (shared or leaves or pad.notes).get(name)
    try:
        if shared is not None and text is None:
            await shared.delete(name, USER, base=base)
        elif shared is not None:
            await move_to_shared(pad.notes, shared, name, text, USER, base=base)
        elif text is None:
            pad.notes.delete(name, USER, base=base)
        elif leaves is not None:
            await move_to_session(pad.notes, leaves, name, text, USER, base=base)
        else:
            pad.notes.write(name, text, USER, base=base)
        now = (shared or pad.notes).get(name)
        if before is not None and now is not None:
            stale = out_of_date(before.text or "", now, _notes(agent))
        _save(agent)
    except NoteConflict as newer:
        conflict = newer.current.to_dict()
    return {
        **agent_memory(agent),
        "conflict": conflict,
        "stale": [
            {"words": words, "name": note.name, "where": note.where}
            for words, notes in stale
            for note in notes
        ],
    }


def _save(agent: Any) -> None:
    """Persist the memory at once: no turn may follow that would do it."""
    if getattr(agent, "_session_output", None) is not None:
        agent.save_scratchpad()
        return
    store = getattr(agent, "session_store", None)
    if store is None or not hasattr(store, "save_state"):
        return
    pad = agent.scratchpad
    try:
        store.save_state(
            agent.config.name, scratchpad=pad.to_dict(), notes=pad.saved_entries()
        )
    except Exception as e:  # pragma: no cover - defensive
        logger.warning(
            "scratchpad snapshot persist skipped",
            agent=getattr(getattr(agent, "config", None), "name", "?"),
            error=str(e),
            exc_info=True,
        )
