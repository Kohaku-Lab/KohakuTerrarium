"""Record what stands beside the talk: notes, slips, the ends of jobs, answers of commands."""

from typing import Any

from kohakuterrarium.core.memory.model import (
    CHANGED_EVENT,
    SEEN_EVENT,
    NoteChange,
    Pair,
)
from kohakuterrarium.core.slips.model import SLIP_EVENT, Slip
from kohakuterrarium.session.history.told import JOB_TOLD


class SessionMemoryMixin:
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

    def record_slip(self, slip: Slip, turn: Any, branch: Any, path: Any) -> None:
        """Record a slip at the place where the model reads it."""
        path = [tuple(pair) for pair in path] if path is not None else None
        self._append_event_at(SLIP_EVENT, slip.payload(), turn, branch, path)

    def record_told(self, row: dict[str, Any]) -> None:
        """Record a message that told the model of its jobs, behind what is said so far."""
        self._recover_open_text()
        self._flush_text_segment()
        self._append_event(JOB_TOLD, row)

    def record_answer(self, kind: str, row: dict[str, Any]) -> None:
        """Record what a command answered, behind what is said so far."""
        self._record(kind, row)
