"""Whether a session file records that a pearl was deleted, known without its events."""

from typing import Any

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

PEARLS_DELETED_KEY = "counters:pearls_deleted"


class PearlDeletionsMixin:
    """Keep one row about the event log: whether a deletion of a pearl is in it.

    A file without the row says nothing about its events.
    """

    # Owned by the handle and events append parts.
    _flush: Any
    _event_seq: dict[str, int]
    state: Any

    def pearls_deleted(self) -> bool | None:
        """Whether an event of this file deletes a pearl; None when that is not known."""
        noted = self.state.get(PEARLS_DELETED_KEY)
        # The table gives a bool back as a number.
        return bool(noted) if isinstance(noted, int) else None

    def note_pearls_deleted(self, found: bool) -> None:
        """Keep what a look at every event ``found``, or the deletion about to be written.

        A deletion that was noted stays noted.
        """
        if self._flush is None:
            return
        with self._flush.lock:
            try:
                noted = self.pearls_deleted()
                if noted is None or (found and not noted):
                    self.state[PEARLS_DELETED_KEY] = found
            except Exception as e:
                logger.warning("Pearl deletions not noted", error=str(e), exc_info=True)

    def forget_pearls_deleted(self) -> None:
        """Say nothing of the events any more, for others were put in their place."""
        self.state.delete(PEARLS_DELETED_KEY)

    def _begin_pearls_deleted(self) -> None:
        """Note for a file without events that none of them deletes a pearl."""
        if not self._event_seq:
            self.note_pearls_deleted(False)


__all__ = ["PEARLS_DELETED_KEY", "PearlDeletionsMixin"]
