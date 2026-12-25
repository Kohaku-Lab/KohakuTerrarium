"""What the sub-agents and helpers of a creature cost, by job."""

from collections.abc import Iterable, Mapping
from typing import Any

from kohakuterrarium.llm.cost import (
    add_cost,
    cost_fields,
    estimated_cost,
    no_cost,
    paid_usd,
)

_RUNNING = "subagent_token_usage"
_ENDED = "subagent_result"
_FORMER_NAMES = {
    "prompt_tokens": "tokens_in",
    "completion_tokens": "tokens_out",
    "cached_tokens": "tokens_cached",
}


class ChildCosts:
    """The cost of each job from its reports, which hold all that its run used so far.

    A job that is continued reports from zero again. ``is_whole`` says that what the
    saved session has is in it.
    """

    def __init__(self) -> None:
        self.is_whole = False
        # By job: what its earlier runs cost, and the newest report of the last one.
        self._earlier: dict[str, dict[str, float]] = {}
        self._newest: dict[str, tuple[float, dict[str, float]]] = {}

    def report(self, job: str, used: Mapping[str, Any]) -> None:
        """Take over a report of ``job`` that carries its cost."""
        size, cost = _size(used), cost_fields(used)
        if not size or not cost:
            return
        before, last = self._newest.get(job, (0, {}))
        if size < before:
            add_cost(self._earlier.setdefault(job, no_cost()), last)
        self._newest[job] = (size, cost)

    def take_saved(self, events: Iterable[Mapping[str, Any]]) -> None:
        """Add the jobs in the ``events`` of a saved session, each job once."""
        saved = ChildCosts()
        ended: dict[str, dict[str, Any]] = {}
        for event in events:
            job = str(event.get("job_id") or f"event {event.get('event_id')}")
            if event.get("type") == _RUNNING:
                saved.report(job, _with_cost(event))
            elif event.get("type") == _ENDED:
                ended[job] = _with_cost(event)
        for job, event in ended.items():
            if job not in saved._newest:
                saved.report(job, event)
        for job in saved._newest:
            if _weight(saved.of(job)) > _weight(self.of(job)):
                self._newest[job] = saved._newest[job]
                self._earlier[job] = saved._earlier.get(job, no_cost())
        self.is_whole = True

    def of(self, job: str) -> dict[str, float]:
        """What one job cost."""
        total = no_cost()
        add_cost(total, self._earlier.get(job, {}))
        add_cost(total, self._newest.get(job, (0, {}))[1])
        return total

    def total(self) -> dict[str, float]:
        """What all of them cost together."""
        total = no_cost()
        for job in self._newest:
            add_cost(total, self.of(job))
        return total


def _size(used: Mapping[str, Any]) -> float:
    both = (used.get("prompt_tokens") or 0) + (used.get("completion_tokens") or 0)
    made = (used.get("pictures") or 0) + (used.get("videos") or 0)
    return (used.get("total_tokens") or both or 0) + made


def _weight(cost: Mapping[str, float]) -> tuple[float, float]:
    return paid_usd(cost), cost["unpriced_tokens"] + cost["covered_tokens"]


def _with_cost(event: Mapping[str, Any]) -> dict[str, Any]:
    """A saved report in today's names, with a cost where it was saved without one."""
    used = {
        name: event.get(name, event.get(former))
        for name, former in _FORMER_NAMES.items()
    }
    model = str(event.get("llm_name") or event.get("model") or "")
    cost = cost_fields(event) or estimated_cost(model, used)
    return {**event, **used, **cost}


__all__ = ["ChildCosts"]
