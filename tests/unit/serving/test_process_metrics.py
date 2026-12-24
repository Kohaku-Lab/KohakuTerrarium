"""The numbers of the Stats page over time; what a turn adds is in the journey."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.serving import process_metrics
from kohakuterrarium.serving.process_metrics import ProcessMetrics


@pytest.fixture
def clock(monkeypatch):
    now = SimpleNamespace(at=1000.0)
    ticking = SimpleNamespace(monotonic=lambda: now.at, time=lambda: now.at)
    monkeypatch.setattr(process_metrics, "time", ticking)
    return now


def test_a_window_forgets_what_lies_before_it(clock):
    metrics = ProcessMetrics()
    for milliseconds in (40.0, 0.0, 30.0, 10.0, 20.0):
        metrics.observe_llm("o", "m", "ok", milliseconds)
    [series] = metrics.snapshot()["histograms"]["llm_response_ms"].values()
    assert series["5m"] == {
        "n": 5,
        "avg_ms": 20.0,
        "p50_ms": 20.0,
        "p95_ms": 38.0,
        "p99_ms": 39.6,
    }
    clock.at += 400
    metrics.observe_llm("o", "m", "ok", 7.777)
    [series] = metrics.snapshot()["histograms"]["llm_response_ms"].values()
    assert (series["5m"]["n"], series["5m"]["p95_ms"]) == (1, 7.78)
    assert series["1h"]["n"] == 6
    clock.at += 4000
    [series] = metrics.snapshot()["histograms"]["llm_response_ms"].values()
    assert set(series["1h"].values()) == {0}


def test_rates_count_calls_in_steps_of_five_seconds(clock):
    metrics = ProcessMetrics()
    for wait in (0, 4, 1, 5):
        clock.at += wait
        metrics.observe_llm("o", "m", "ok", 1.0)
    assert metrics.snapshot()["rates"]["llm"] == [2, 1, 1]
    for _ in range(100):
        clock.at += 5
        metrics.observe_error("tool")
    # A server that runs for months keeps five minutes.
    assert metrics.snapshot()["rates"]["error"] == [1] * 60
    assert metrics.snapshot()["rates"]["llm"] == []


def test_tokens_that_were_not_used_make_no_entry():
    metrics = ProcessMetrics()
    metrics.observe_tokens("o", "m", prompt=0, completion=0)
    assert "tokens_total" not in metrics.snapshot()["counters"]
