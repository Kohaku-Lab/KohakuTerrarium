"""Tell the user at once when what is said is not saved."""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.session.file_note import FILE_NOTE, NOT_SAVED, file_note_text
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class SavingWatchMixin:
    """Shows a line in the chat when writes to the session file begin to fail.

    The line is a ``file_note``, recorded like others when the file takes it. The next
    one comes only after a turn that was saved.
    """

    _agent: Any
    _store: Any

    def _init_saving_watch(self) -> None:
        self._told_unsaved = False
        self._failing = False
        self._loop: asyncio.AbstractEventLoop | None = None
        self._unwatch: Callable[[], None] | None = None
        self._watch_saving()

    def _watch_saving(self) -> None:
        """Hear of the failures of the present store, no longer of a former one."""
        self.stop_watching()
        watch = getattr(self._store, "watch_saving", None)
        if callable(watch):
            self._unwatch = watch(self._not_saved)

    def stop_watching(self) -> None:
        """Hear of no failures any more, as this output is done."""
        unwatch, self._unwatch = self._unwatch, None
        if unwatch is not None:
            unwatch()

    def _saving_turn_started(self) -> None:
        self._loop = asyncio.get_running_loop()

    def _saving_turn_ended(self) -> None:
        self._told_unsaved = self._told_unsaved and self._failing
        self._failing = False

    def _not_saved(self, error: Exception) -> None:
        """Tell of a failed write; any thread may call it."""
        self._failing = True
        if self._told_unsaved or self._loop is None:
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
