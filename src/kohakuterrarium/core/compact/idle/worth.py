"""Whether a compaction now costs less than coming back to the whole conversation.

Both ways are worked out in dollars at the listed prices of the models. What a plan
pays is worked out the same way: it uses up the plan as fast.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.llm.cost import call_cost, estimated_cost, is_unpriced

# The sizes are estimates in part, so a smaller saving counts as none.
_LEAST_SAVING = 0.1


@dataclass(frozen=True)
class Sizes:
    """The tokens that decide it."""

    # The next request without a compaction, and how much of it is in the cache now.
    whole: int
    cached: int
    # What is asked for behind it, the summary, and the request that is left after it.
    asking: int
    answer: int
    left: int
    # The text that another model would read for the summary, instructions included.
    text: int = 0


def _written(tokens: int) -> dict[str, int]:
    """The usage of coming back: nothing is cached, all of it is written anew."""
    return {"prompt_tokens": tokens, "cache_write_tokens": tokens}


def _dollars(cost: Mapping[str, float]) -> float | None:
    return None if is_unpriced(cost) else cost["cost_usd"]


def whole_cost(llm: Any, sizes: Sizes) -> float | None:
    """Coming back to all of it; None when the price is not known."""
    return _dollars(call_cost(llm, _written(sizes.whole)))


def own_cost(llm: Any, sizes: Sizes) -> float | None:
    """A summary by ``llm`` from its cache now, and coming back to what is left."""
    prompt = sizes.whole + sizes.asking
    asked = {
        "prompt_tokens": prompt,
        "cached_tokens": sizes.cached,
        "cache_write_tokens": prompt - sizes.cached,
        "completion_tokens": sizes.answer,
    }
    return _sum(call_cost(llm, asked), call_cost(llm, _written(sizes.left)))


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


__all__ = ["Sizes", "chosen_cost", "own_cost", "pays", "whole_cost"]
