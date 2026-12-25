"""Which way to a summary costs less, and whether an idle conversation is worth one.

The ways are worked out in dollars at the listed prices of the models. They stand for
the use of a plan too, whose own weights are not published.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.llm.cost import call_cost, estimated_cost, is_unpriced

# The sizes are estimates in part, so a smaller saving counts as none.
_LEAST_SAVING = 0.1
# What a cached token costs of a fresh one, for a model without a known price.
_UNPRICED_CACHED = 0.5


@dataclass(frozen=True)
class Sizes:
    """The tokens that decide it."""

    # The next request without a compaction, and how much of it is in the cache now.
    whole: int
    cached: int
    # What is asked for behind it, the summary, and the request that is left after it.
    asking: int
    answer: int
    left: int = 0
    # The text that a summary is written from anew, instructions included.
    text: int = 0


def _written(tokens: int) -> dict[str, int]:
    """The usage of a request of which nothing is cached: all of it is written."""
    return {"prompt_tokens": tokens, "cache_write_tokens": tokens}


def _dollars(cost: Mapping[str, float]) -> float | None:
    return None if is_unpriced(cost) else cost["cost_usd"]


def whole_cost(llm: Any, sizes: Sizes) -> float | None:
    """Coming back to all of it; None when the price is not known."""
    return _dollars(call_cost(llm, _written(sizes.whole)))


def own_cost(llm: Any, sizes: Sizes) -> float | None:
    """A summary by ``llm`` from its cache now, and coming back to what is left."""
    return _sum(_behind(llm, sizes), call_cost(llm, _written(sizes.left)))


def _behind(llm: Any, sizes: Sizes) -> Mapping[str, float]:
    """The request for a summary behind the conversation."""
    prompt = sizes.whole + sizes.asking
    asked = {
        "prompt_tokens": prompt,
        "cached_tokens": sizes.cached,
        "cache_write_tokens": prompt - sizes.cached,
        "completion_tokens": sizes.answer,
    }
    return call_cost(llm, asked)


def cheaper_behind(llm: Any, sizes: Sizes) -> bool:
    """Whether ``llm`` writes a summary for less from its cache than from the text."""
    behind = _dollars(_behind(llm, sizes))
    answer = {"completion_tokens": sizes.answer}
    anew = _dollars(call_cost(llm, {**_written(sizes.text), **answer}))
    if behind is not None and anew is not None:
        return behind < anew
    fresh = sizes.whole + sizes.asking - sizes.cached
    return fresh + sizes.cached * _UNPRICED_CACHED < sizes.text


def chosen_cost(llm: Any, model: str, sizes: Sizes) -> float | None:
    """The same with a summary that ``model`` writes from the text."""
    asked = {"prompt_tokens": sizes.text, "completion_tokens": sizes.answer}
    return _sum(estimated_cost(model, asked), call_cost(llm, _written(sizes.left)))


def _sum(*costs: Mapping[str, float]) -> float | None:
    dollars = [_dollars(cost) for cost in costs]
    return None if None in dollars else sum(dollars)


def pays(cost: float | None, whole: float | None) -> bool:
    """Whether ``cost`` is clearly less than ``whole``; an unknown price never is."""
    if cost is None or whole is None:
        return False
    return cost < whole * (1 - _LEAST_SAVING)


__all__ = [
    "Sizes",
    "cheaper_behind",
    "chosen_cost",
    "own_cost",
    "pays",
    "whole_cost",
]
