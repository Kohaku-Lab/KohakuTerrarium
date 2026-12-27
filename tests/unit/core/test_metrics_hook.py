"""Unit tests for :mod:`kohakuterrarium.core.metrics_hook`."""

from kohakuterrarium.core.metrics_hook import MetricsHook


def test_each_subscriber_hears_once_what_it_has_a_method_for_until_it_leaves():
    class OnlyModels:
        def __init__(self):
            self.heard = []

        def observe_llm(self, provider, model, status, duration_ms, agent=None):
            self.heard.append(model)

    class Everything(OnlyModels):
        def observe_error(self, source, agent=None):
            self.heard.append(source)

    hook, few, all_of_it = MetricsHook(), OnlyModels(), Everything()
    for subscriber in (few, all_of_it, all_of_it):
        hook.subscribe(subscriber)
    hook.observe_error("tool")
    hook.observe_llm("openai", "m", "ok", 1.0)
    hook.unsubscribe(all_of_it)
    hook.observe_llm("openai", "late", "ok", 1.0)
    assert few.heard == ["m", "late"]
    assert all_of_it.heard == ["tool", "m"]
