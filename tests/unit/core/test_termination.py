"""Unit tests for :mod:`kohakuterrarium.core.termination`.

The :class:`TerminationChecker` drives the agent's stop conditions
— max turns, max duration, idle timeout and plugin-contributed
checkers. The tests below use a frozen monotonic clock so duration /
idle assertions are deterministic.
"""

import pytest

from kohakuterrarium.core.termination import (
    TerminationChecker,
    TerminationConfig,
    TerminationDecision,
)
from kohakuterrarium.utils.timing import work_clock
from kohakuterrarium.utils.timing.work_clock import WaitGroup

# ── helpers ─────────────────────────────────────────────────────────


class _Clock:
    """Deterministic monotonic-clock stand-in."""

    def __init__(self, t0: float = 1000.0):
        self.t = t0

    def __call__(self) -> float:
        return self.t

    def tick(self, dt: float) -> None:
        self.t += dt


@pytest.fixture
def clock(monkeypatch):
    from kohakuterrarium.core import termination as t

    c = _Clock()
    monkeypatch.setattr(t.time, "monotonic", c)
    monkeypatch.setattr(work_clock, "awake", c)
    return c


class _StubManager:
    """Mimics :class:`PluginManager.collect_termination_checkers`."""

    def __init__(self, checkers):
        self._checkers = checkers

    def collect_termination_checkers(self):
        return list(self._checkers)


# ── built-in conditions ────────────────────────────────────────────


class TestMaxDuration:

    def test_waits_for_a_person_do_not_count(self, clock):
        seen: list[float] = []

        def record(ctx):
            seen.append(ctx.elapsed)

        waits = WaitGroup()
        c = TerminationChecker(TerminationConfig(max_duration=5.0))
        c.attach_plugins(_StubManager([("p", record)]))
        c.attach_waits(waits)
        c.start()
        clock.tick(4.0)
        waits.pause()
        clock.tick(3600.0)
        waits.resume()
        assert c.should_terminate() is False
        assert c.elapsed == 4.0 and seen == [4.0]
        clock.tick(1.0)
        assert c.should_terminate() is True

        c.start()  # a second run begins at zero and still follows the waits
        waits.pause()
        clock.tick(3600.0)
        waits.resume()
        assert c.should_terminate() is False and c.elapsed == 0.0


class TestIdleTimeout:

    def test_only_the_quiet_since_the_last_activity_counts(self, clock):
        c = TerminationChecker(TerminationConfig(idle_timeout=3.0))
        c.start()
        clock.tick(2.5)
        c.record_activity()
        clock.tick(2.5)
        assert c.should_terminate() is False
        clock.tick(0.5)
        assert c.should_terminate() is True

    def test_a_wait_of_any_group_is_not_idle_time(self, clock):
        c = TerminationChecker(TerminationConfig(idle_timeout=3.0, max_duration=3.0))
        person, service = WaitGroup(), WaitGroup()
        c.attach_waits(person, service)
        c.start()
        service.pause()
        clock.tick(3600.0)
        assert c.should_terminate() is False
        service.resume()
        clock.tick(2.5)
        assert c.should_terminate() is False
        clock.tick(1.0)
        assert c.should_terminate() is True


# ── plugin-supplied checkers ───────────────────────────────────────


class TestPluginCheckers:

    @pytest.mark.parametrize(
        ("vote", "stops"),
        [
            (lambda ctx: TerminationDecision(True, "enough"), True),
            (lambda ctx: TerminationDecision(True), True),
            (lambda ctx: TerminationDecision(False, "not yet"), False),
            (lambda ctx: "stop", False),
            (lambda ctx: 1 / 0, False),
        ],
    )
    def test_only_a_decision_ends_the_run_and_it_has_a_reason(self, clock, vote, stops):
        c = TerminationChecker(TerminationConfig())
        c.attach_plugins(_StubManager([("plug", vote)]))
        c.start()
        assert c.should_terminate() is stops
        assert bool(c.reason) is stops

    def test_ctx_carries_state(self, clock):
        c = TerminationChecker(TerminationConfig())
        seen = []

        def capture(ctx):
            seen.append(ctx)
            return None

        c.attach_plugins(_StubManager(checkers=[("p", capture)]))
        c.attach_scratchpad("SCR")  # stored verbatim
        c.record_tool_result({"tool": "bash"})
        c.start()
        clock.tick(1.5)
        c.record_turn()
        c.record_turn()
        clock.tick(0.5)
        # NB: ``start()`` resets recent_tool_results — record after start.
        c.record_tool_result({"tool": "read"})
        c.should_terminate(last_output="hi")

        ctx = seen[-1]
        assert ctx.turn_count == 2
        assert ctx.elapsed >= 2.0
        assert ctx.idle_time >= 0.0
        assert ctx.last_output == "hi"
        assert ctx.scratchpad == "SCR"
        # ``recent_tool_results`` is a copy, not the live list.
        assert ctx.recent_tool_results == [{"tool": "read"}]


# ── builtins fire BEFORE plugins ───────────────────────────────────


class TestBuiltinsFirst:
    def test_max_turns_skips_plugin_check(self, clock):
        c = TerminationChecker(TerminationConfig(max_turns=1))
        plugin_called = []

        def vote(_ctx):
            plugin_called.append(True)
            return TerminationDecision(should_stop=True, reason="plugin")

        c.attach_plugins(_StubManager(checkers=[("p", vote)]))
        c.start()
        c.record_turn()
        assert c.should_terminate() is True
        assert "Max turns" in c.reason  # not "plugin"
        assert plugin_called == []


# ── start() resets everything ──────────────────────────────────────


class TestStartResets(object):
    def test_start_clears_prior_state(self, clock):
        c = TerminationChecker(TerminationConfig(max_turns=2))
        c.start()
        c.record_turn()
        c.record_turn()
        assert c.should_terminate() is True
        # Re-start — fresh run.
        clock.tick(100)
        c.start()
        assert c.should_terminate() is False
        assert c.reason == ""
        assert c.turn_count == 0
