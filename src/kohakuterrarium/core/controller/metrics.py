"""Metrics instrumentation for controller LLM calls."""

import time
from contextlib import contextmanager
from typing import Any

from kohakuterrarium.core.metrics_hook import llm_identity, metrics, observe_usage
from kohakuterrarium.llm.usage import lost_usage


class _LLMCallTimer:
    """Carry mutable completion status across a streaming call."""

    __slots__ = ("status",)

    def __init__(self) -> None:
        self.status = "ok"


@contextmanager
def time_llm_call(llm: Any):
    """Measure an LLM stream and emit status, latency, error, and token metrics.

    The yielded timer lets callers mark interruption without raising. Exceptions
    are recorded as errors and re-raised, while latency is observed in all cases.
    """
    provider, model = llm_identity(llm)
    t0 = time.monotonic()
    timer = _LLMCallTimer()
    try:
        yield timer
    except Exception:
        timer.status = "error"
        metrics.observe_error("controller")
        raise
    finally:
        metrics.observe_llm(
            provider, model, timer.status, (time.monotonic() - t0) * 1000.0
        )
        emit_token_metrics(llm)


def emit_token_metrics(llm: Any) -> None:
    """Emit the tokens of the last answer, and of requests that gave none."""
    last = getattr(llm, "last_usage", None) or getattr(llm, "_last_usage", None)
    for usage in (*lost_usage(llm), *([last] if last else [])):
        observe_usage(llm, usage)
