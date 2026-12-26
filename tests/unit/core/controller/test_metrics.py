"""What the statistics hear of a request to a model."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.core.controller.metrics import emit_token_metrics, time_llm_call
from kohakuterrarium.core.metrics_hook import metrics
from kohakuterrarium.llm.cost import no_cost


class _Statistics:
    """A subscriber that keeps what it hears."""

    def __init__(self):
        self.heard = []

    def observe_llm(self, provider, model, status, duration_ms, agent=None):
        self.heard.append((provider, model, status))

    def observe_tokens(self, *counted, agent=None, cost=None):
        self.heard.append((counted, cost))

    def observe_error(self, source, agent=None):
        self.heard.append(source)


@pytest.fixture
def heard():
    statistics = _Statistics()
    metrics.subscribe(statistics)
    yield statistics.heard
    metrics.unsubscribe(statistics)


@pytest.mark.parametrize(
    "llm, usage, counted, cost",
    [
        (
            {"provider_name": "openai", "model": "m"},
            {
                "prompt_tokens": 5,
                "completion_tokens": 7,
                "cached_tokens": 3,
                "cache_creation_input_tokens": 1,
            },
            ("openai", "m", 5, 7, 3, 1),
            {"unpriced_tokens": 12},
        ),
        (
            {"provider_name": "o", "config": SimpleNamespace(model="of-config")},
            {"cache_read_input_tokens": 8},
            ("o", "of-config", 0, 0, 8, 0),
            {},
        ),
        (
            {},
            {"prompt_tokens": 4},
            ("unknown", "unknown", 4, 0, 0, 0),
            {"unpriced_tokens": 4},
        ),
        (
            {"provider_name": "codex", "model": "gpt-6-sol"},
            {"prompt_tokens": 100_000},
            ("codex", "gpt-6-sol", 100_000, 0, 0, 0),
            {"cost_usd": 0.2, "covered_usd": 0.2, "covered_tokens": 100_000},
        ),
    ],
    ids=["all counts", "names of other providers", "no names", "a price"],
)
def test_the_tokens_of_a_request_are_told_with_their_cost(
    heard, llm, usage, counted, cost
):
    emit_token_metrics(SimpleNamespace(**llm, last_usage=usage))
    assert heard == [(counted, {**no_cost(), **cost})]


def test_a_request_that_fails_counts_as_an_error(heard):
    llm = SimpleNamespace(provider_name="o", model="m")
    with pytest.raises(RuntimeError, match="boom"):
        with time_llm_call(llm):
            raise RuntimeError("boom")
    assert heard == ["controller", ("o", "m", "error")]
