"""What was said last in a session that runs on another machine, read behind the lists.

The copy that this computer has of such a session is without the finished conversation,
which is made from the whole record then. A list shows what it knew of it, and one thread
reads all of these copies, one after the other and each as seldom as that takes long.
"""

import threading
import time
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.session.mirror.writer import SESSION_ENDED
from kohakuterrarium.studio.persistence.session_index.reconcile import (
    read_entry_from_disk,
)
from kohakuterrarium.studio.persistence.session_index.refresh import reconcile_guarded
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.utils.file.look import file_key
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# The events of a session after which its last answer is whole.
TURN_OVER = frozenset({"processing_end", "processing_error", SESSION_ENDED})
# A copy is read again after so many times the time that its last reading took.
REST = 20


@dataclass
class _Due:
    """A copy that is to be read from ``at`` on, for the row that ``index`` has of it."""

    index: SessionIndex
    path: Path
    at: float


class LateTalk:
    """Reads the copies whose rows lack what was said last."""

    def __init__(self) -> None:
        self._news = threading.Condition()
        self._due: dict[str, _Due] = {}
        # When each copy may be read again.
        self._rests_until: dict[str, float] = {}
        self._reads = False
        # The copy that is read now, and whether it need not rest after that.
        self._now, self._again = "", False

    def want(self, index: SessionIndex, path: Path) -> None:
        """Have ``path`` read once it has rested."""
        key = file_key(path)
        with self._news:
            if key in self._due and self._due[key].index is index:
                return
            self._due[key] = _Due(index, path, self._rests_until.get(key, 0.0))
            self._news.notify()
            if not self._reads:
                self._reads = True
                threading.Thread(
                    target=self._run, name="late-talk", daemon=True
                ).start()

    def soon(self, path: Path) -> None:
        """``path`` need not rest: a turn ended in it, or somebody opens it."""
        key = file_key(path)
        with self._news:
            self._rests_until.pop(key, None)
            self._again |= key == self._now
            if due := self._due.get(key):
                due.at = 0.0
                self._news.notify()

    def _run(self) -> None:
        while (due := self._next()) is not None:
            began, goes_on = time.monotonic(), False
            try:
                goes_on = self._read(due)
            except Exception as exc:  # noqa: BLE001 - the next list asks for it again
                logger.warning(
                    "What was said last is not read",
                    path=str(due.path),
                    error=str(exc),
                    exc_info=True,
                )
            ended = time.monotonic()
            with self._news:
                rests = 0.0 if self._again else REST * (ended - began)
                self._rests_until[self._now] = until = ended + rests
                if (asked := self._due.get(self._now)) is not None:
                    # A list asked for it again while it was read.
                    asked.at = until
                self._now, self._again = "", False
            if goes_on:
                self.want(due.index, due.path)

    def _next(self) -> _Due | None:
        """The copy to read now, waited for; None when there is none any more."""
        with self._news:
            while self._due:
                key = min(self._due, key=lambda one: self._due[one].at)
                left = self._due[key].at - time.monotonic()
                if left <= 0:
                    self._now = key
                    return self._due.pop(key)
                self._news.wait(left)
            self._reads = False
            return None

    @staticmethod
    def _read(due: _Due) -> bool:
        """Read one copy into its row; whether the session went on meanwhile."""
        with due.index.reading_late() as is_open:
            row = due.index.stored_row(due.path.name) if is_open else None
            if row is None or not row.get("talk_due"):
                return False
            entry = read_entry_from_disk(due.path, row)
            return entry is not None and due.index.keep_talk(entry)


late_talk = LateTalk()


def look(
    session_dir: Path,
    index: SessionIndex,
    *,
    full_rescan: bool = False,
    running: Collection[str] = (),
) -> None:
    """:func:`reconcile_guarded` for a list, which does not wait for what was said last
    in the sessions of other machines."""
    reconcile_guarded(
        session_dir, index, full_rescan=full_rescan, running=running, leave_talk=True
    )
    for path in index.lacking_talk():
        late_talk.want(index, path)


__all__ = ["TURN_OVER", "LateTalk", "late_talk", "look"]
