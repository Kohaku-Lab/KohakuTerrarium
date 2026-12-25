"""Unit tests for :mod:`kohakuterrarium.session.store.events.flush`."""

from contextlib import contextmanager

import pytest
from kohakuvault import Vault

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
    """A file of events that counts its commits, and refuses the first ones."""

    def __init__(self, path):
        self.vault = Vault(path)
        self.flushes = self.fail = self.said = 0
        self._batch, self.vault.batch = self.vault.batch, self._counted

    @contextmanager
    def _counted(self):
        if self.fail:
            self.fail -= 1
            raise OSError("flush failed")
        with self._batch():
            yield
        self.flushes += 1

    def pipeline(self, *, n=3, seconds=60.0):
        timers = _Timers()
        self.writes = HeldWrites(timer_factory=timers)
        self.writes.open(self.vault)
        self.table = self.writes.table("events", buffers=True)
        self.pipe = EventFlushPipeline(
            self.writes, every_n=n, every_seconds=seconds, timer_factory=timers
        )
        return self.pipe, timers

    def append(self, **how):
        self.said += 1
        self.table[str(self.said)] = self.said
        self.pipe.appended(**how)


@pytest.fixture
def events(tmp_path):
    made = _Events(tmp_path / "events.db")
    yield made
    made.writes.let_go()


def test_n_gate_commits_every_n(events):
    pipe, _ = events.pipeline(n=3)
    events.append()
    events.append()
    assert events.flushes == 0 and pipe.unflushed == 2
    events.append()
    assert events.flushes == 1 and pipe.unflushed == 0


def test_time_gate_counts_from_the_first_buffered_event(events, monkeypatch):
    now = [100.0]
    monkeypatch.setattr(flush_mod.time, "monotonic", lambda: now[0])
    pipe, _ = events.pipeline(n=0, seconds=5.0)
    now[0] = 200.0
    events.append()
    now[0] = 204.0
    events.append()
    assert events.flushes == 0, "a pause before the events is not their age"
    now[0] = 205.0
    events.append()
    assert events.flushes == 1 and pipe.unflushed == 0


def test_an_urgent_event_takes_the_others_along(events):
    pipe, timers = events.pipeline(n=0, seconds=60.0)
    events.append()
    events.append(now=True)
    assert events.flushes == 1 and pipe.unflushed == 0
    assert timers.live() == []
    events.append()
    assert events.flushes == 1


def test_events_of_one_block_commit_together(events):
    pipe, _ = events.pipeline(n=2)
    with pipe.together():
        for _ in range(5):
            events.append(now=True)
        assert events.flushes == 0
    assert events.flushes == 1


def test_disabled_gates_wait_for_explicit_flush(events):
    pipe, timers = events.pipeline(n=0, seconds=0)
    for _ in range(10):
        events.append()
    assert events.flushes == 0 and timers.made == []
    pipe.flush()
    assert events.flushes == 1 and pipe.unflushed == 0


@pytest.mark.parametrize("gate", ["count", "time", "explicit"])
def test_a_failed_commit_is_tried_again_until_it_succeeds(events, gate):
    events.fail = 2
    pipe, timers = events.pipeline(n=1 if gate == "count" else 0, seconds=0.1)
    events.append()
    if gate == "time":
        timers.live()[0].fire()
    elif gate == "explicit":
        with pytest.raises(OSError, match="flush failed"):
            pipe.flush()
    events.append(now=True)
    for _ in range(2):
        [timer] = timers.live()
        assert timer.interval == RETRY_SECONDS and events.flushes == 0
        timer.fire()
    assert events.flushes == 1 and timers.live() == []


def test_one_timer_flushes_what_waits(events):
    pipe, timers = events.pipeline(n=100, seconds=2.0)
    events.append()
    events.append()
    assert len(timers.made) == 1 and timers.made[0].interval == 2.0
    timers.made[0].fire()
    assert events.flushes == 1
    events.append()
    assert len(timers.made) == 2 and timers.made[1].started


def test_an_explicit_flush_leaves_no_timer(events):
    pipe, timers = events.pipeline(n=100, seconds=1.0)
    events.append()
    pipe.flush()
    assert timers.live() == [] and events.flushes == 1


def test_close_commits_and_stops_timers(events):
    pipe, timers = events.pipeline(n=100, seconds=1.0)
    events.append()
    pipe.close()
    assert events.flushes == 1
    assert timers.made[0].cancelled
    events.append()
    assert timers.live() == []
    # A timer that raced past cancel() still finds the pipeline closed.
    timers.made[0].cancelled = False
    timers.made[0].fire()
    assert events.flushes == 1
