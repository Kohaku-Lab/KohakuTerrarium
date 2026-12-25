"""Tell the user at once when what is said is not saved."""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.core.conversation.file_note import (
    FILE_NOTE,
    NOT_SAVED,
    SAVED_AGAIN,
    file_note_text,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.computer import computer_refusal
from kohakuterrarium.utils.logging import get_logger

in_all_languages = deferred("kohakuterrarium.core.config.words:in_all_languages")

logger = get_logger(__name__)


class SavingWatchMixin:
    """Shows a line in the chat while writes to the session file fail.

    The line is a ``file_note``, recorded like others when the file takes it. There is
    one at a time; ``SAVED_AGAIN`` tells whoever watches that it is over: when all that
    waited is in the file, or after a turn in which nothing failed.
    """

    _agent: Any
    _store: Any

    def _init_saving_watch(self) -> None:
        # Whether a line was shown that still holds.
        self._told_unsaved = False
        # Whether a write failed since the last turn ended.
        self._failing = False
        # Whether rows wait in memory for the file.
        self._waiting = False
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
        untold, self._untold = self._untold, ""
        if untold:
            self._told_unsaved = True
            self._tell_unsaved(untold)

    def _saving_turn_ended(self) -> None:
        if not self._failing:
            self._line_is_over()
        self._failing = self._waiting

    def _saving_changed(self, error: Exception | None) -> None:
        """Hear that a write failed, or with None that all is in the file."""
        self._waiting = error is not None
        if error is None:
            self._untold = ""
            self._line_is_over()
        else:
            self.not_saved(error)

    def not_saved(self, error: Exception) -> None:
        """Tell of a failed write; any thread may call it."""
        self._failing = True
        if self._told_unsaved:
            return
        if self._loop is None:
            self._untold = self._why(error)
            return
        self._told_unsaved = True
        self._soon(self._tell_unsaved, self._why(error))

    def _why(self, error: Exception) -> str:
        return str(computer_refusal(error, self._store.path) or error)

    def _line_is_over(self) -> None:
        if self._told_unsaved:
            self._told_unsaved = False
            self._soon(self._tell, SAVED_AGAIN, "", {})

    def _soon(self, tell: Callable[..., None], *args: Any) -> None:
        """Run ``tell`` on the loop of the turns, in the order of the calls."""
        try:
            self._loop.call_soon_threadsafe(tell, *args)
        except RuntimeError:
            logger.warning("Nobody left to tell whether a session is saved")

    def _tell_unsaved(self, error: str) -> None:
        note: dict[str, Any] = {"kind": NOT_SAVED, "error": error.rstrip(".")}
        if said := in_all_languages(error):
            note["said"] = {one: text.rstrip(".。") for one, text in said.items()}
        self._tell(FILE_NOTE, file_note_text(note), {"note": note})

    def _tell(self, activity: str, detail: str, metadata: dict[str, Any]) -> None:
        router = getattr(self._agent, "output_router", None)
        if router is not None:
            router.notify_activity(activity, detail, metadata=metadata)
