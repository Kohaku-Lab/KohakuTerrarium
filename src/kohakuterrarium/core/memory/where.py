"""Find a note by name in the session, the team or the kept ones, and move one."""

from typing import Any

from kohakuterrarium.core.memory.kept.notes import kept_of
from kohakuterrarium.core.memory.model import CREATURE, SESSION, NoteChange
from kohakuterrarium.core.memory.shared import SharedNotes
from kohakuterrarium.core.memory.store import NoteConflict, Notes
from kohakuterrarium.core.memory.team.board import team_of


def shared_places(agent: Any) -> dict[str, SharedNotes]:
    """The notes ``agent`` shares, by place: those of its team before the kept ones."""
    places = (team_of(agent), kept_of(agent))
    return {place.place_name: place for place in places if place is not None}


def find_note(
    notes: Notes, shared: dict[str, SharedNotes], name: str, where: str = ""
) -> NoteChange | None:
    """The note ``name`` in ``where``; without a place the session's own first."""
    found = notes.get(name) if where in ("", SESSION) else None
    for place, others in shared.items():
        if found is None and where in ("", place):
            found = others.get(name)
    return found


async def move_to_session(
    notes: Notes,
    shared: SharedNotes,
    name: str,
    text: str,
    by: str,
    *,
    base: str | None = None,
) -> NoteChange:
    """Save a note of the session in place of the team or kept one, which goes.

    ``base`` is the change id of the latter. A note of the session that says
    something else stays, and stops the move. Words the creature knows stay known.
    """
    own, former = notes.get(name), shared.get(name)
    if own is not None and own.text != text:
        raise NoteConflict(own)
    knew = former is not None and former.text == text and notes.has_seen(former)
    await shared.delete(name, by, base=base)
    saved = own or notes.write(name, text, by)
    if knew:
        notes.mark_seen([saved], notes.now())
    return saved


async def move_to_shared(
    notes: Notes,
    shared: SharedNotes,
    name: str,
    text: str,
    by: str,
    *,
    base: str | None = None,
) -> NoteChange:
    """Save a team or kept note; the session's note of that name goes, as it is replaced.

    ``base`` may be the change id of either. The session's note stays when it
    says something its writer has not seen. Words the creature knows stay known.
    """
    own = notes.get(name)
    of_own = own is not None and base == own.id
    moves = own is not None and (base is None or of_own or own.text == text)
    saved = await shared.write(name, text, by, base="" if of_own else base)
    if own is not None and own.text == saved.text and notes.has_seen(own):
        shared.mark_read(saved, CREATURE)
    if moves:
        try:
            notes.delete(name, by, base=None if base is None else own.id)
        except NoteConflict:
            pass
    return saved
