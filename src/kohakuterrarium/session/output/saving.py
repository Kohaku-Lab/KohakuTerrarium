"""Tell the user at once when what is said is not saved."""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.session.file_note import FILE_NOTE, NOT_SAVED, file_note_text
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class SavingWatchMixin:
    """Shows a line in the chat when writes to the session file begin to fail.

    The line is a ``file_note``, recorded like others when the file takes it. A turn
    gets one at most, and none when the turn before had one and nothing was saved since.
    """

    _agent: Any
    _store: Any

    def _init_saving_watch(self) -> None:
        self._told_unsaved = False
        self._failing = False
        # Whether rows wait in memory for the file.
        self._waiting = False
        # Whether all that waited was written since the last line.
        self._written = False
        self._in_turn = False
        # Why nothing was saved before the first turn, which tells of it.
        self._untold = ""
        self._loop: asyncio.AbstractEventLoop | None = None
        self._unwatch: Callable[[], None] | None = None
        self._watch_saving()

    def _watch_saving(self) -> None:
        """Hear of the failures of the present store, no longer of a former one."""
        self.stop_watching()
        watch = getattr(self._store, "watch_saving", None)
        if callable(watch):
            self._unwatch = watch(self._saving_changed)

    def stop_watching(self) -> None:
        """Hear of no failures any more, as this output is done."""
        unwatch, self._unwatch = self._unwatch, None
        if unwatch is not None:
            unwatch()

    def _saving_turn_started(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._in_turn = True
        untold, self._untold = self._untold, ""
        if untold:
            self._told_unsaved = True
            self._tell_unsaved(untold)

    def _saving_turn_ended(self) -> None:
        self._in_turn = False
        self._told_unsaved = self._told_unsaved and self._failing
        self._failing = self._waiting
        self._may_tell_again()

    def _may_tell_again(self) -> None:
        if self._written and not self._waiting and not self._in_turn:
            self._told_unsaved = self._written = False

    def _saving_changed(self, error: Exception | None) -> None:
        """Hear that a write failed, or with None that all is in the file."""
        self._waiting = error is not None
        self._written = self._written or error is None
        if error is None:
            self._untold = ""
            self._may_tell_again()
        else:
            self.not_saved(error)

    def not_saved(self, error: Exception) -> None:
        """Tell of a failed write; any thread may call it."""
        self._failing = True
        if self._told_unsaved:
            return
        if self._loop is None:
            self._untold = str(error)
            return
        self._told_unsaved = True
        try:
            self._loop.call_soon_threadsafe(self._tell_unsaved, str(error))
        except RuntimeError:
            logger.warning("Nobody left to tell that a session was not saved")

    def _tell_unsaved(self, error: str) -> None:
        router = getattr(self._agent, "output_router", None)
        if router is not None:
            note = {"kind": NOT_SAVED, "error": error}
            router.notify_activity(
                FILE_NOTE, file_note_text(note), metadata={"note": note}
            )
