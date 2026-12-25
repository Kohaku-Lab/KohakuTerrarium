"""Write the notes of a session about its own file."""

from typing import Any

from kohakuterrarium.core.conversation.file_note import FILE_NOTE, UNREADABLE
from kohakuterrarium.session.store.records.conversation.snapshot import unreadable_rows
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# In the state of a creature: the damage already noted.
_NOTED = ":noted_damage"


def add_file_note(
    store: Any, kind: str, *, agent: str | None = None, file: str = "", **facts: Any
) -> dict | None:
    """Record a note with ``agent``, else with the first creature; None without any."""
    agent = agent or _first_agent(store)
    if agent is None:
        return None
    data = {"kind": kind, "file": file, **facts}
    _, event_id = store.append_event(agent, FILE_NOTE, data)
    logger.warning("Session file note", agent=agent, kind=kind, file=file)
    return {"type": FILE_NOTE, "event_id": event_id, **data}


def _first_agent(store: Any) -> str | None:
    agents = store.meta.get("agents") or store.discover_agents_from_events()
    return next(iter(agents), None)


def note_unreadable(store: Any, agent: str, *, entries: int = 0) -> dict | None:
    """Note what of ``agent`` a resume could not read, the same damage once.

    ``entries`` of its log are damaged, and the rows met while its conversation
    and its state were read.
    """
    conversation = unreadable_rows(store, agent)
    state = [
        name
        for name in getattr(store.state, "damaged", ())
        if name.startswith(f"{agent}:")
    ]
    # What belongs to the whole session is told once, by its first creature.
    shared = getattr(store.meta, "damaged", ()) if agent == _first_agent(store) else ()
    others = sorted({*state, *shared} - set(conversation))
    damaged = conversation + others + ([f"events:{entries}"] if entries else [])
    if not damaged:
        return None
    known = store.state.get(f"{agent}{_NOTED}") or []
    if not set(damaged) - set(known):
        return None
    store.state[f"{agent}{_NOTED}"] = sorted({*known, *damaged})
    return add_file_note(
        store,
        UNREADABLE,
        agent=agent,
        entries=entries,
        others=len(others),
        conversation=bool(conversation),
    )
