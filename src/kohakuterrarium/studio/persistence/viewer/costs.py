"""The cost of recorded token events, estimated where the record has only tokens."""

from collections.abc import Iterator
from datetime import datetime, timezone
from functools import cache
from typing import Any

from kohakuterrarium.core.compact.shown import COMPACTION_ENDS
from kohakuterrarium.llm.cost import cost_fields, estimated_cost, provider_of
from kohakuterrarium.llm.profiles.backends import is_subscription

_OWN = frozenset({"token_usage", "turn_token_usage"})
_CHILD = frozenset({"subagent_token_usage", "subagent_result"})
_UNKNOWN = ("", "")
_INFO = frozenset({"session_info", "activity:session_info"})


def _model_of(event: dict[str, Any]) -> tuple[str, str]:
    """The API id and the selector an event names; the selector names the provider."""
    selector = str(event.get("llm_name") or "")
    model = str(event.get("model") or selector)
    return (model, selector or model) if model else _UNKNOWN


def _tokens(event: dict[str, Any]) -> dict[str, Any]:
    return {
        "prompt_tokens": event.get("prompt_tokens", event.get("tokens_in")),
        "completion_tokens": event.get("completion_tokens", event.get("tokens_out")),
        "cached_tokens": event.get("cached_tokens", event.get("tokens_cached")),
    }


def _with_names(
    events: list[dict[str, Any]],
) -> Iterator[tuple[dict[str, Any], tuple[str, str] | None]]:
    """Every event; a token event with the model that the agent, or the sub-agent,
    used at that point."""
    named = (_model_of(event) for event in events if event.get("type") in _INFO)
    current = next((name for name in named if name != _UNKNOWN), _UNKNOWN)
    children: dict[str, tuple[str, str]] = {}
    for event in events:
        kind = event.get("type")
        job = str(event.get("job_id") or "")
        used = None
        if kind in _INFO:
            named_now = _model_of(event)
            current = current if named_now == _UNKNOWN else named_now
        elif kind == "subagent_call":
            children[job] = _model_of(event)
        elif kind in _OWN or kind in _CHILD:
            used = current if kind in _OWN else _model_of(event)
            if used == _UNKNOWN:
                used = children.get(job, _UNKNOWN)
        elif kind in COMPACTION_ENDS and "prompt_tokens" in event:
            used = _model_of(event)
            used = current if used == _UNKNOWN else used
        yield event, used


def with_costs(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """``events`` with a cost on every token event.

    An event without one, or recorded while the price was not known, counts as tokens
    of the model the agent, or the sub-agent, used at that point, at the prices of that
    day.
    """
    covered = cache(is_subscription)
    out = []
    for event, used in _with_names(events):
        if used is not None and _is_open(cost_fields(event)):
            model, selector = used
            cost = estimated_cost(
                model,
                _tokens(event),
                _moment(event.get("ts")),
                covered(provider_of(selector)),
                selector,
            )
            event = {**event, **cost}
        out.append(event)
    return out


def _is_open(cost: dict[str, float]) -> bool:
    """Whether what an event cost is still to be worked out."""
    return not cost or bool(cost["unpriced_tokens"] and not cost["cost_usd"])


def with_models(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """``events`` with ``used_model`` on every token event, a selector where known."""
    return [
        event if used is None else {**event, "used_model": used[1]}
        for event, used in _with_names(events)
    ]


def _moment(ts: Any) -> datetime | None:
    if isinstance(ts, bool) or not isinstance(ts, (int, float)):
        return None
    try:
        return datetime.fromtimestamp(ts, timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


__all__ = ["with_costs", "with_models"]
