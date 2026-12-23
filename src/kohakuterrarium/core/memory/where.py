"""Find a note by name in the session or among the kept ones, and keep one."""

from kohakuterrarium.core.memory.kept.notes import KeptNotes
from kohakuterrarium.core.memory.model import CREATURE, KEPT, SESSION, NoteChange
from kohakuterrarium.core.memory.store import NoteConflict, Notes


def find_note(
    notes: Notes, kept: KeptNotes | None, name: str, where: str = ""
) -> NoteChange | None:
    """The note ``name`` in ``where``; without a place the session's own first."""
    found = notes.get(name) if where != KEPT else None
    if found is None and kept is not None and where != SESSION:
        found = kept.get(name)
    return found


async def move_to_kept(
    notes: Notes,
    kept: KeptNotes,
    name: str,
    text: str,
    by: str,
    *,
    base: str | None = None,
) -> NoteChange:
    """Save a kept note; the session's note of that name goes, as it is replaced.

    ``base`` may be the change id of either. The session's note stays when it
    says something its writer has not seen. Words the creature knows stay known.
    """
    own = notes.get(name)
    of_own = own is not None and base == own.id
    moves = own is not None and (base is None or of_own or own.text == text)
    saved = await kept.write(name, text, by, base="" if of_own else base)
    if own is not None and own.text == saved.text and notes.has_seen(own):
        kept.mark_read(saved, CREATURE)
    if moves:
        try:
            notes.delete(name, by, base=None if base is None else own.id)
        except NoteConflict:
            pass
    return saved
