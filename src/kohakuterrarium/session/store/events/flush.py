"""Commit a session's buffered event rows in groups."""

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How long a failed commit waits before it is tried again, at least.
RETRY_SECONDS = 1.0


class EventFlushPipeline:
    """The gate of the events write-back cache: what is written together.

    Buffered events commit ``every_seconds`` after the first of them, when
    there are ``every_n``, with an append marked ``now``, and on explicit
    ``flush``. A gate set to 0 is off. ``on_failure`` hears of each commit of its
    own that failed, on the thread that tried it.
    """

    def __init__(
        self,
        events: Any,
        *,
        every_n: int,
        every_seconds: float,
        on_failure: Callable[[Exception], None] = lambda error: None,
        timer_factory: Callable[..., threading.Timer] = threading.Timer,
    ) -> None:
        self._events = events
        self._every_n = every_n
        self._every_seconds = every_seconds
        self._on_failure = on_failure
        self._timer_factory = timer_factory
        self._lock = threading.RLock()
        self._unflushed = 0
        # When the oldest buffered event came in; None while nothing is buffered.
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
            if self._since is None:
                self._since = time.monotonic()
            self._run_gate()

    def _run_gate(self) -> None:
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
            self._now = False
            self._since = time.monotonic()
            self._cancel_timer()
            self._arm_timer(max(self._every_seconds, RETRY_SECONDS))
            self._on_failure(e)

    def flush(self) -> None:
        """Commit everything buffered now; a failure propagates."""
        with self._lock:
            self._commit()

    def close(self) -> None:
        """Stop the timer and commit what is buffered."""
        with self._lock:
            self._closed = True
            self._cancel_timer()
            self._commit()

    def _commit(self) -> None:
        self._events.flush_cache()
        self._cancel_timer()
        self._unflushed = 0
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
            if not self._closed and self._unflushed:
                self._try_commit()
