"""Whether others changed a pearl of a session file, known without its events."""

from typing import Any

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

PEARLS_BY_OTHERS_KEY = "counters:pearls_by_others"


class PearlChangesMixin:
    """Keep one row about the event log: whether a change of a pearl by
    another than its maker is in it; a deletion is one.

    A file without the row says nothing about its events.
    """

    # Owned by the handle and events append parts.
    _flush: Any
    _event_seq: dict[str, int]
    state: Any

    def pearls_by_others(self) -> bool | None:
        """Whether an event of this file records one; None when that is not known."""
        noted = self.state.get(PEARLS_BY_OTHERS_KEY)
        # The table gives a bool back as a number.
        return bool(noted) if isinstance(noted, int) else None

    def note_pearls_by_others(self, found: bool) -> None:
        """Keep what a look at every event ``found``, or the change about to be written.

        A change that was noted stays noted.
        """
        if self._flush is None:
            return
        with self._flush.lock:
            try:
                noted = self.pearls_by_others()
                if noted is None or (found and not noted):
                    self.state[PEARLS_BY_OTHERS_KEY] = found
            except Exception as e:
                logger.warning("Pearl changes not noted", error=str(e), exc_info=True)

    def forget_pearls_by_others(self) -> None:
        """Say nothing of the events any more, for others were put in their place."""
        self.state.delete(PEARLS_BY_OTHERS_KEY)

    def _begin_pearls_by_others(self) -> None:
        """Note for a file without events that others changed no pearl."""
        if not self._event_seq:
            self.note_pearls_by_others(False)


__all__ = ["PEARLS_BY_OTHERS_KEY", "PearlChangesMixin"]
