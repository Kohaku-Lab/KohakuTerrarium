"""Commit the rows of a session that wait in memory in groups."""

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from kohakuterrarium.session.vault.held import HeldWrites
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class EventFlushPipeline:
    """The gate of the rows that wait in memory: what is written together.

    Rows commit ``every_seconds`` after the first of them, when there are
    ``every_n`` events, with an append marked ``now``, and on explicit
    ``flush``. A gate set to 0 is off. After a failed commit the gates rest:
    ``writes`` tries again by itself.
    """

    def __init__(
        self,
        writes: HeldWrites,
        *,
        every_n: int,
        every_seconds: float,
        timer_factory: Callable[..., threading.Timer] = threading.Timer,
    ) -> None:
        self._writes = writes
        writes.gate = self
        self._every_n = every_n
        self._every_seconds = every_seconds
        self._timer_factory = timer_factory
        self._lock = threading.RLock()
        self._unflushed = 0
        # Whether rows of other tables wait.
        self._rows = False
        # When the oldest waiting row came in; None while nothing waits.
        self._since: float | None = None
        self._timer: threading.Timer | None = None
        self._closed = False
        self._together = 0
        self._now = False

    @property
    def lock(self) -> threading.RLock:
        """Held while an append assigns its id and buffers its rows."""
        return self._lock

    @property
    def unflushed(self) -> int:
        return self._unflushed

    @property
    def timed(self) -> bool:
        return self._every_seconds > 0 and not self._closed

    @contextmanager
    def together(self) -> Iterator[None]:
        """Hold back a commit until the events appended inside are all buffered."""
        with self._lock:
            self._together += 1
        try:
            yield
        finally:
            with self._lock:
                self._together -= 1
                if self._unflushed:
                    self._run_gate()

    def appended(self, count: int = 1, *, now: bool = False) -> None:
        """Count buffered events and run the gate; ``now`` commits them at once."""
        with self._lock:
            self._unflushed += count
            self._now = self._now or now
            self._entered()

    def wait(self) -> None:
        """Commit the rows of other tables with the events that follow, or by time."""
        with self._lock:
            self._rows = True
            self._entered()

    def _entered(self) -> None:
        if self._since is None:
            self._since = time.monotonic()
        self._run_gate()

    def _run_gate(self) -> None:
        if self._writes.failure is not None:
            return
        if self._together:
            self._arm_timer(self._every_seconds)
            return
        full = 0 < self._every_n <= self._unflushed
        late = 0 < self._every_seconds <= time.monotonic() - self._since
        if self._now or full or late:
            self._try_commit()
        else:
            self._arm_timer(self._every_seconds)

    def _try_commit(self) -> None:
        try:
            self._commit()
        except Exception as e:
            logger.warning("Events flush failed", error=str(e), exc_info=True)

    def flush(self) -> None:
        """Commit everything buffered now; a failure propagates."""
        if self._writes.failure is not None:
            # Appends go on during this attempt.
            self._writes.commit()
        with self._lock:
            self._commit()

    def flush_or_hold(self) -> None:
        """``commit_or_hold``, unless this thread writes rows that are to wait."""
        if not self._writes.holding:
            self.commit_or_hold()

    def commit_or_hold(self) -> None:
        """Commit what is in memory now, or leave it when the file refuses."""
        with self._lock:
            if self._writes.failure is None:
                self._try_commit()

    def close(self) -> None:
        """Stop the timers and commit what is buffered."""
        self._writes.close()
        with self._lock:
            self._closed = True
            self._cancel_timer()
            self._commit()

    def _commit(self) -> None:
        self._cancel_timer()
        self._writes.commit()
        self._unflushed = 0
        self._rows = False
        self._since = None
        self._now = False

    def _arm_timer(self, seconds: float) -> None:
        if self._closed or self._timer is not None or self._every_seconds <= 0:
            return
        timer = self._timer_factory(seconds, self._fire)
        timer.daemon = True
        self._timer = timer
        timer.start()

    def _cancel_timer(self) -> None:
        timer, self._timer = self._timer, None
        if timer is not None:
            timer.cancel()

    def _fire(self) -> None:
        with self._lock:
            self._timer = None
            if self._closed or self._writes.failure is not None:
                return
            if self._unflushed or self._rows:
                self._try_commit()
