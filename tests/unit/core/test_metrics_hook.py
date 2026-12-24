"""Unit tests for :mod:`kohakuterrarium.core.metrics_hook`."""

import pytest

from kohakuterrarium.core.metrics_hook import (
    MetricsHook,
)


class _Recorder:
    """Subscriber that captures every observe_* call."""

    def __init__(self):
        self.calls: list[tuple[str, tuple, dict]] = []

    def observe_llm(self, *a, **kw):
        self.calls.append(("observe_llm", a, kw))

    def observe_tokens(self, *a, **kw):
        self.calls.append(("observe_tokens", a, kw))

    def observe_tool(self, *a, **kw):
        self.calls.append(("observe_tool", a, kw))

    def observe_subagent(self, *a, **kw):
        self.calls.append(("observe_subagent", a, kw))

    def observe_error(self, *a, **kw):
        self.calls.append(("observe_error", a, kw))

    def observe_plugin_hook(self, *a, **kw):
        self.calls.append(("observe_plugin_hook", a, kw))


@pytest.fixture
def hook():
    return MetricsHook()


# ── subscribe / unsubscribe / reset ──────────────────────────────


class TestSubscriptionLifecycle:
    def test_subscribe_idempotent(self, hook):
        r = _Recorder()
        hook.subscribe(r)
        hook.subscribe(r)
        hook.observe_error("x")
        # Single delivery because subscribe is idempotent.
        assert len(r.calls) == 1

    def test_unsubscribe(self, hook):
        r = _Recorder()
        hook.subscribe(r)
        hook.unsubscribe(r)
        hook.observe_error("x")
        assert r.calls == []


# ── fan-out ──────────────────────────────────────────────────────


class TestPartialSubscriber:
    def test_missing_method_silently_skipped(self, hook):
        class Partial:
            def observe_llm(self, *a, **kw):
                self.seen = True

        p = Partial()
        hook.subscribe(p)
        # observe_tool isn't on the subscriber — fan-out must not crash.
        hook.observe_tool("bash", "ok", 1.0)
        # observe_llm DOES exist — still delivered.
        hook.observe_llm("openai", "m", "ok", 1.0)
        assert getattr(p, "seen", False) is True


class TestMultipleSubscribers:
    def test_all_receive(self, hook):
        r1, r2, r3 = _Recorder(), _Recorder(), _Recorder()
        hook.subscribe(r1)
        hook.subscribe(r2)
        hook.subscribe(r3)
        hook.observe_error("source")
        assert len(r1.calls) == 1
        assert len(r2.calls) == 1
        assert len(r3.calls) == 1
