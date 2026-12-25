"""Read a creature's notes from its session (blocking)."""

from typing import Any

from kohakuterrarium.core.memory.model import (
    CHANGED_EVENT,
    EARLIER,
    SEEN_EVENT,
    TEAM,
    NoteChange,
    Pair,
)
from kohakuterrarium.core.memory.team.board import saved_notes
from kohakuterrarium.core.scratchpad import Scratchpad, split_saved
from kohakuterrarium.session.machines.holder import TEAM_KEY


def _note_events(store: Any, agent: str) -> list[dict]:
    digest = store.event_digest(agent)
    with store.digest_lock:
        seqs = digest.memory_seqs() if digest.complete else None
    if seqs is None:
        events = store.get_events(agent)
        return [e for e in events if e.get("type") in (CHANGED_EVENT, SEEN_EVENT)]
    found = store.get_events_at_seqs(agent, seqs)
    return [found[seq] for seq in seqs if seq in found]


def _seen(event: dict) -> list[tuple[str, Pair | None]]:
    pair = event.get("pair")
    where = (int(pair[0]), int(pair[1])) if pair else None
    return [(str(change_id), where) for change_id in event.get("change_ids") or ()]


def restore_scratchpad(
    store: Any, agent: str, pad: Scratchpad, *, settled: bool = False
) -> int:
    """Load the notes and code entries of ``agent`` into ``pad``; count the notes.

    ``settled`` says that the saved state is as new as the event log; the log is
    then left alone when no note was ever recorded.

    A session saved before notes existed has only the scratchpad snapshot: its
    text entries become notes that count on every branch.
    """
    saved = store.load_note_entries(agent)
    if saved is None:
        changes, code = split_saved(store.load_scratchpad(agent))
    else:
        code = dict(saved.get("code") or {})
        changes = [
            NoteChange(name=name, text=text, by=EARLIER, at=0.0, id=f"earlier:{name}")
            for name, text in (saved.get("earlier") or {}).items()
        ]
    seen: list[tuple[str, Pair | None]] = []
    skip = settled and saved is not None and not saved.get("recorded", True)
    for event in [] if skip else _note_events(store, agent):
        if event.get("type") == SEEN_EVENT:
            seen.extend(_seen(event))
        elif (change := NoteChange.from_event(event)) is not None:
            changes.append(change)
    pad.restore_code(code)
    pad.notes.load(changes, seen)
    pad.notes.load_files((saved or {}).get("files") or ())
    return len(pad.notes)


def team_history(store: Any, name: str) -> list[NoteChange]:
    """Every recorded change of the team note ``name``, the oldest first."""
    agents = store.load_meta().get("agents") or ()
    events = [event for agent in agents for event in _note_events(store, agent)]
    changes = (NoteChange.from_event(event) for event in events)
    found = [c for c in changes if c and (c.where, c.name) == (TEAM, name)]
    return sorted(found, key=lambda change: change.at)


def saved_memory(
    store: Any, agent: str, branch_view: dict[int, int] | None
) -> dict[str, Any]:
    """The notes of ``agent`` on a branch and those of its team, the newest first.

    As a running creature answers, but for the notes kept for later sessions: those
    are on its machine alone.
    """
    pad = Scratchpad()
    restore_scratchpad(store, agent, pad)
    digest = store.event_digest(agent)
    with store.digest_lock:
        path = set(digest.select(branch_view).items())
    notes = [*reversed(pad.notes.at(path).values()), *reversed(saved_notes(store))]
    meta = store.load_meta()
    return {
        "notes": [note.to_dict() for note in notes],
        "kept": None,
        "team": len(meta.get("agents") or ()) > 1 or bool(meta.get(TEAM_KEY)),
    }
