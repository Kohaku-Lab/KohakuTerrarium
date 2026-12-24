"""Unit tests for :mod:`kohakuterrarium.session.store.events.flush`."""

import threading
from contextlib import closing

import pytest
from kohakuvault import KVault

import kohakuterrarium.session.store.events.flush as flush_mod
from kohakuterrarium.session.store.events.flush import EventFlushPipeline
from kohakuterrarium.session.vault.held import RETRY_SECONDS, HeldWrites


class _Timers:
    """Timer factory whose timers fire only when the test says so."""

    def __init__(self):
        self.made = []

    def __call__(self, interval, callback):
        timer = _ManualTimer(interval, callback)
        self.made.append(timer)
        return timer

    def live(self):
        return [t for t in self.made if t.started and not t.cancelled and not t.fired]


class _ManualTimer:
    def __init__(self, interval, callback):
        self.interval, self.callback = interval, callback
        self.started = self.cancelled = self.fired = False
        self.daemon = False

    def start(self):
        self.started = True

    def cancel(self):
        self.cancelled = True

    def fire(self):
        assert self.daemon and not self.cancelled
        self.fired = True
        self.callback()


class _Events:
    def __init__(self, fail=0):
        self.flushes, self.fail = 0, fail

    def enable_cache(self, **sizes):
        pass

    def flush_cache(self):
        if self.fail:
            self.fail -= 1
            raise OSError("flush failed")
        self.flushes += 1
        return 0


def _pipeline(events=None, *, n=3, seconds=60.0, timers=None):
    timers = timers if timers is not None else _Timers()
    writes = HeldWrites(timer_factory=timers)
    writes.table(events or _Events(), buffers=True)
    pipe = EventFlushPipeline(
        writes,
        every_n=n,
        every_seconds=seconds,
        timer_factory=timers,
    )
    return pipe, timers


class TestGates:
    def test_n_gate_commits_every_n(self):
        events = _Events()
        pipe, _ = _pipeline(events, n=3)
        pipe.appended()
        pipe.appended()
        assert events.flushes == 0 and pipe.unflushed == 2
        pipe.appended()
        assert events.flushes == 1 and pipe.unflushed == 0

    def test_time_gate_counts_from_the_first_buffered_event(self, monkeypatch):
        now = [100.0]
        monkeypatch.setattr(flush_mod.time, "monotonic", lambda: now[0])
        events = _Events()
        pipe, _ = _pipeline(events, n=0, seconds=5.0)
        now[0] = 200.0
        pipe.appended()
        now[0] = 204.0
        pipe.appended()
        assert events.flushes == 0, "a pause before the events is not their age"
        now[0] = 205.0
        pipe.appended()
        assert events.flushes == 1 and pipe.unflushed == 0

    def test_an_urgent_event_takes_the_others_along(self):
        events = _Events()
        pipe, timers = _pipeline(events, n=0, seconds=60.0)
        pipe.appended()
        pipe.appended(now=True)
        assert events.flushes == 1 and pipe.unflushed == 0
        assert timers.live() == []
        pipe.appended()
        assert events.flushes == 1

    def test_events_of_one_block_commit_together(self):
        events = _Events()
        pipe, _ = _pipeline(events, n=2)
        with pipe.together():
            for _ in range(5):
                pipe.appended(now=True)
            assert events.flushes == 0
        assert events.flushes == 1

    def test_disabled_gates_wait_for_explicit_flush(self):
        events = _Events()
        pipe, timers = _pipeline(events, n=0, seconds=0)
        for _ in range(10):
            pipe.appended()
        assert events.flushes == 0 and timers.made == []
        pipe.flush()
        assert events.flushes == 1 and pipe.unflushed == 0

    @pytest.mark.parametrize("gate", ["count", "time", "explicit"])
    def test_a_failed_commit_is_tried_again_until_it_succeeds(self, gate):
        events = _Events(fail=2)
        pipe, timers = _pipeline(events, n=1 if gate == "count" else 0, seconds=0.1)
        pipe.appended()
        if gate == "time":
            timers.live()[0].fire()
        elif gate == "explicit":
            with pytest.raises(OSError, match="flush failed"):
                pipe.flush()
        pipe.appended(now=True)
        for _ in range(2):
            [timer] = timers.live()
            assert timer.interval == RETRY_SECONDS and events.flushes == 0
            timer.fire()
        assert events.flushes == 1 and timers.live() == []


class TestTimer:
    def test_one_timer_flushes_what_waits(self):
        events = _Events()
        pipe, timers = _pipeline(events, n=100, seconds=2.0)
        pipe.appended()
        pipe.appended()
        assert len(timers.made) == 1 and timers.made[0].interval == 2.0
        timers.made[0].fire()
        assert events.flushes == 1
        pipe.appended()
        assert len(timers.made) == 2 and timers.made[1].started

    def test_an_explicit_flush_leaves_no_timer(self):
        events = _Events()
        pipe, timers = _pipeline(events, n=100, seconds=1.0)
        pipe.appended()
        pipe.flush()
        assert timers.live() == [] and events.flushes == 1

    def test_real_timer_flushes_without_appends(self, tmp_path):
        file = str(tmp_path / "e.db")
        with closing(KVault(file, table="events")) as events:
            writes = HeldWrites()
            writes.table(events, buffers=True)
            pipe = EventFlushPipeline(writes, every_n=1000, every_seconds=0.05)
            done = threading.Event()
            real = events.flush_cache

            def flush_cache():
                result = real()
                done.set()
                return result

            events.flush_cache = flush_cache
            with pipe.lock:
                events["a:e0"] = b"row"
                pipe.appended()
            assert done.wait(30)
            # Held by the timer's thread until its commit has ended.
            with pipe.lock:
                assert pipe.unflushed == 0
            with closing(KVault(file, table="events")) as other:
                assert other["a:e0"] == b"row"
            pipe.close()


class TestClose:
    def test_close_commits_and_stops_timers(self):
        events = _Events()
        pipe, timers = _pipeline(events, n=100, seconds=1.0)
        pipe.appended()
        pipe.close()
        assert events.flushes == 1
        assert timers.made[0].cancelled
        pipe.appended()
        assert timers.live() == []
        # A timer that raced past cancel() still finds the pipeline closed.
        timers.made[0].cancelled = False
        timers.made[0].fire()
        assert events.flushes == 1

    def test_lock_is_reentrant(self):
        pipe, _ = _pipeline(n=1)
        with pipe.lock:
            pipe.appended()
            pipe.flush()
