"""A creature's memory as the user reads and changes it."""

from typing import Any

from kohakuterrarium.core.memory.kept.notes import kept_of
from kohakuterrarium.core.memory.model import KEPT, SESSION, USER, check_name
from kohakuterrarium.core.memory.store import NoteConflict
from kohakuterrarium.core.memory.where import move_to_kept
from kohakuterrarium.core.scratchpad import is_reserved_scratchpad_key
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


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
    """The notes of the live branch and the kept ones as last read, the newest first.

    ``kept`` tells whom the kept notes are shared with, None when there are none.
    """
    kept = kept_of(agent)
    notes = [*reversed(agent.scratchpad.notes.current().values())]
    if kept is not None:
        notes += reversed(kept.current().values())
    place = kept.place.to_dict() if kept is not None and kept.place else None
    return {"notes": [note.to_dict() for note in notes], "kept": place}


async def read_memory(agent: Any) -> dict[str, Any]:
    """:func:`agent_memory` with the kept notes as they are on disk now."""
    if (kept := kept_of(agent)) is not None:
        await kept.refresh()
    return agent_memory(agent)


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
    A session note saved as ``kept`` moves there.
    """
    kept = kept_of(agent)
    if where not in (SESSION, KEPT):
        raise ValueError(f"Unknown place for a note: {where}")
    if where == KEPT and kept is None:
        raise ValueError("The memory of this creature is off")
    pad = agent.scratchpad
    name = check_name(name)
    if where == SESSION and pad.is_code_entry(name):
        raise ValueError(f"A plugin keeps its own data under the name '{name}'")
    conflict = None
    try:
        if where == KEPT and text is None:
            await kept.delete(name, USER, base=base)
        elif where == KEPT:
            await move_to_kept(pad.notes, kept, name, text, USER, base=base)
        elif text is None:
            pad.notes.delete(name, USER, base=base)
        else:
            pad.notes.write(name, text, USER, base=base)
        _save(agent)
    except NoteConflict as newer:
        conflict = newer.current.to_dict()
    return {**agent_memory(agent), "conflict": conflict}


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
