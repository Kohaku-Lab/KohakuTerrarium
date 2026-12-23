"""Log what the event loop is doing when it stops responding.

A short timer on the loop records that it is alive. A daemon thread checks
that record and, once it is older than the threshold, logs where the loop
thread is. Records hold code positions, thread names, and durations only.
"""

import asyncio
import gc
import os
import sys
import threading
import time
from dataclasses import dataclass
from types import FrameType

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

THRESHOLD_ENV = "KT_LOOP_STALL_MS"
LOG_EVERY_ENV = "KT_LOOP_STALL_LOG_SECONDS"
THRESHOLD_MS = 500.0
LOG_EVERY_SECONDS = 10.0

_MIN_THRESHOLD_MS = 20.0
_LOOP_FRAMES = 20
_OTHER_THREADS = 6
_SOURCE_ROOTS = ("/site-packages/", "/src/", "/Lib/", "/lib/")
# Where a thread that waits for work, a lock or another thread stands.
# Everything else in these files is a short call that a busy thread makes too.
_WAITING = frozenset(
    {
        ("threading.py", "wait"),
        ("threading.py", "join"),
        ("threading.py", "_wait_for_tstate_lock"),
        ("threading.py", "__enter__"),
        ("threading.py", "run"),
        ("thread.py", "_worker"),
        ("selectors.py", "select"),
        ("selectors.py", "_select"),
        ("windows_events.py", "_poll"),
    }
)


@dataclass(frozen=True)
class WatchdogSettings:
    """When a stall is logged, and how often. A threshold of 0 turns it off."""

    threshold: float = THRESHOLD_MS / 1000
    log_every: float = LOG_EVERY_SECONDS

    @classmethod
    def from_env(cls) -> "WatchdogSettings":
        """Settings from ``KT_LOOP_STALL_MS`` and ``KT_LOOP_STALL_LOG_SECONDS``."""
        threshold = _number(THRESHOLD_ENV, THRESHOLD_MS)
        if threshold:
            threshold = max(threshold, _MIN_THRESHOLD_MS)
        return cls(threshold / 1000, _number(LOG_EVERY_ENV, LOG_EVERY_SECONDS))


def _number(name: str, default: float) -> float:
    text = os.environ.get(name, "").strip()
    if not text:
        return default
    try:
        value = float(text)
    except ValueError:
        value = -1.0
    if not 0 <= value < float("inf"):
        logger.warning("Ignoring an invalid setting", setting=name, value=text)
        return default
    return value


class LoopWatchdog:
    """Watch the event loop it is started on until it is stopped."""

    def __init__(self, settings: WatchdogSettings | None = None) -> None:
        self._settings = settings or WatchdogSettings.from_env()
        self._period = min(max(self._settings.threshold / 4, 0.005), 0.25)
        self._stopped = threading.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._timer: asyncio.TimerHandle | None = None
        self._loop_thread = 0
        self._beat = 0.0
        # The longest finished stall the watching thread has not looked at.
        self._missed = 0.0
        self._gc_started = 0.0
        self._gc_longest = 0.0
        self._next_log = 0.0
        self._unlogged = 0

    def start(self) -> None:
        """Begin watching the running loop. Does nothing when turned off."""
        if not self._settings.threshold or self._loop is not None:
            return
        self._loop = asyncio.get_running_loop()
        self._loop_thread = threading.get_ident()
        self._beat = time.perf_counter()
        self._timer = self._loop.call_later(self._period, self._tick)
        gc.callbacks.append(self._on_gc)
        threading.Thread(target=self._watch, name="kt-watchdog", daemon=True).start()

    def stop(self) -> None:
        """Stop watching. Safe to call twice and when never started."""
        self._stopped.set()
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        self._forget_gc()

    def _forget_gc(self) -> None:
        try:
            gc.callbacks.remove(self._on_gc)
        except ValueError:
            pass

    def _tick(self) -> None:
        now = time.perf_counter()
        late = now - self._beat - self._period
        if late > self._settings.threshold:
            self._missed = max(self._missed, late)
        self._beat = now
        if not self._stopped.is_set():
            self._timer = self._loop.call_later(self._period, self._tick)

    def _on_gc(self, phase: str, _info: dict) -> None:
        now = time.perf_counter()
        if phase == "start":
            self._gc_started = now
        elif self._gc_started:
            self._gc_longest = max(self._gc_longest, now - self._gc_started)

    def _watch(self) -> None:
        """Body of the watching thread."""
        stalled_since: float | None = None
        logged = False
        while not self._stopped.wait(self._period) and not self._loop.is_closed():
            beat = self._beat
            late = time.perf_counter() - beat - self._period
            if stalled_since is not None and beat != stalled_since:
                # Taken before logging: the loop may end another stall meanwhile.
                ended, self._missed = self._missed, 0.0
                if logged:
                    logger.warning(
                        "Event loop responds again", stalled_ms=round(ended * 1000)
                    )
                else:
                    self._unlogged += 1
                stalled_since, logged = None, False
            if late > self._settings.threshold:
                stalled_since = beat
                logged |= self._report(late, running=True)
            elif self._missed:
                missed, self._missed = self._missed, 0.0
                if not self._report(missed, running=False):
                    self._unlogged += 1
            else:
                self._gc_longest = 0.0
        self._forget_gc()

    def _report(self, late: float, *, running: bool) -> bool:
        """Log one stall unless one was logged recently; True when it was logged."""
        now = time.perf_counter()
        if now < self._next_log:
            return False
        self._next_log = now + self._settings.log_every
        frames = sys._current_frames()
        stack = _stack(frames.get(self._loop_thread), _LOOP_FRAMES)
        busy = self._busy_threads(frames)
        # Held frames would keep the local variables of every thread alive.
        frames.clear()
        fields = {
            "stalled_ms": round(late * 1000),
            "gc_pause_ms": round(self._gc_longest * 1000),
            "busy_threads": busy,
            "stalls_not_logged": self._unlogged,
        }
        self._unlogged, self._gc_longest = 0, 0.0
        if running:
            logger.warning(
                "Event loop is not responding", loop_stack=" > ".join(stack), **fields
            )
        else:
            # This thread was held up as well, so the loop has already moved on.
            logger.warning("Event loop did not respond for a while", **fields)
        return True

    def _busy_threads(self, frames: dict[int, FrameType]) -> str:
        """Where the threads that are not waiting for work are."""
        names = {thread.ident: thread.name for thread in threading.enumerate()}
        busy = []
        for ident, frame in frames.items():
            if ident in (self._loop_thread, threading.get_ident()):
                continue
            code = frame.f_code
            if (os.path.basename(code.co_filename), code.co_name) in _WAITING:
                continue
            stack = _stack(frame, 60)
            if not stack:
                continue
            own = [place for place in stack if place.startswith("kohakuterrarium/")]
            places = dict.fromkeys([*own[-1:], stack[-1]])
            busy.append(f"{names.get(ident, 'unnamed')}: {' > '.join(places)}")
        return "; ".join(busy[:_OTHER_THREADS]) or "none"


def _stack(frame: FrameType | None, limit: int) -> list[str]:
    """The innermost ``limit`` code positions of a thread, outermost first."""
    places: list[str] = []
    while frame is not None and len(places) < limit:
        if frame.f_code.co_filename != __file__:
            places.append(_place(frame))
        frame = frame.f_back
    return places[::-1]


def _place(frame: FrameType) -> str:
    """``file:line:function``, without the folders above the package."""
    path = frame.f_code.co_filename.replace("\\", "/")
    for root in _SOURCE_ROOTS:
        if root in path:
            path = path.rsplit(root, 1)[1]
            break
    else:
        path = path.rsplit("/", 1)[-1]
    return f"{path}:{frame.f_lineno}:{frame.f_code.co_name}"
