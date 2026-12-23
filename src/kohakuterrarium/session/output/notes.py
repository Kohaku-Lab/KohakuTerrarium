"""Record changes of notes, and which of them the model has read."""

from kohakuterrarium.core.notes.model import (
    CHANGED_EVENT,
    SEEN_EVENT,
    NoteChange,
    Pair,
)


class SessionNotesMixin:
    """Write note events under the turn they belong to, or under none."""

    def record_note(self, change: NoteChange) -> None:
        """Record one change; one without a turn counts on every branch."""
        turn, branch = change.pair or (None, None)
        path = self._current_parent_path() if change.pair else None
        self._append_event_at(CHANGED_EVENT, change.payload(), turn, branch, path)

    def record_notes_seen(self, ids: list[str], pair: Pair | None) -> None:
        """Record that the model has read these changes, in turn ``pair``."""
        # Filed under no turn: the turn may be long past when this is written.
        data = {"change_ids": ids, "pair": list(pair) if pair else None}
        self._append_event_at(SEEN_EVENT, data, None, None, None)
