"""What tokens cost: one shape for a call, a turn, a sub-agent and a session.

The shape has four numbers that add up over calls:

- ``cost_usd``: what the tokens with a known price cost by API
- ``covered_usd``: the part of it that a subscription pays
- ``covered_tokens``: tokens that a subscription pays, priced or not
- ``unpriced_tokens``: tokens of models without a known price
"""

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from kohakuterrarium.llm.presets.prices import Rates, price_of
from kohakuterrarium.llm.profiles.backends import is_subscription
from kohakuterrarium.llm.profiles.types import model_identity_for

COST_FIELDS = ("cost_usd", "covered_usd", "covered_tokens", "unpriced_tokens")
_MILLION = 1_000_000


def _number(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return max(0, value)


def _count(usage: Mapping[str, Any], *names: str) -> int:
    return int(next((n for name in names if (n := _number(usage.get(name)))), 0))


def no_cost() -> dict[str, float]:
    """The shape before any token."""
    return dict.fromkeys(COST_FIELDS, 0)


def cost_fields(record: Mapping[str, Any]) -> dict[str, float]:
    """The cost ``record`` carries, or ``{}`` when nobody worked it out."""
    if not any(record.get(name) is not None for name in COST_FIELDS):
        return {}
    return {name: _number(record.get(name)) for name in COST_FIELDS}


def add_cost(total: dict[str, Any], part: Mapping[str, Any]) -> None:
    """Add the cost ``part`` carries to ``total``."""
    for name, value in cost_fields(part).items():
        total[name] = (total.get(name) or 0) + value


def _dollars(rates: Rates, usage: Mapping[str, Any], hour_cache: bool) -> float:
    """Cached and cache-writing tokens are part of ``prompt_tokens``."""
    prompt = _count(usage, "prompt_tokens")
    cached = min(
        _count(usage, "cached_tokens", "cache_read_input_tokens"),
        prompt,
    )
    written = min(
        _count(usage, "cache_creation_input_tokens", "cache_write_tokens"),
        prompt - cached,
    )
    write_rate = rates.cache_write_hour if hour_cache else rates.cache_write
    parts = (
        (prompt - cached - written, rates.input),
        (cached, rates.cached),
        (written, write_rate),
        (_count(usage, "completion_tokens"), rates.output),
    )
    return (
        sum(count * (rates.input if rate is None else rate) for count, rate in parts)
        / _MILLION
    )


def _shape(
    usage: Mapping[str, Any], dollars: float | None, covered: bool
) -> dict[str, float]:
    tokens = _count(usage, "prompt_tokens") + _count(usage, "completion_tokens")
    return {
        "cost_usd": dollars or 0,
        "covered_usd": (dollars or 0) if covered else 0,
        "covered_tokens": tokens if covered else 0,
        "unpriced_tokens": tokens if dollars is None else 0,
    }


def identity(llm: Any) -> tuple[str, str]:
    """The provider and the API model id of a model handle, ``""`` when unknown."""
    provider = model_identity_for(llm).provider
    provider = provider or getattr(llm, "_credential_provider", "")
    provider = provider or getattr(llm, "provider_name", "")
    model = getattr(llm, "model", "")
    model = model or getattr(getattr(llm, "config", None), "model", "")
    return str(provider or ""), str(model or "")


def selector_of(llm: Any) -> str:
    """How a model handle is chosen, ``provider/preset``, as far as it is known."""
    provider, model = identity(llm)
    name = model_identity_for(llm).preset or model
    return f"{provider}/{name}" if provider and name else name


def call_cost(llm: Any, usage: Mapping[str, Any]) -> dict[str, float]:
    """What one request to ``llm`` cost, given the usage it reported.

    A provider that reports the dollars itself (``cost_usd``) is believed.
    """
    provider, model = identity(llm)
    covered = is_subscription(provider)
    if usage.get("cost_usd") is not None:
        return _shape(usage, _number(usage["cost_usd"]), covered)
    extra = getattr(llm, "extra_body", None)
    extra = extra if isinstance(extra, dict) else {}
    tier = getattr(llm, "service_tier", "") or extra.get("service_tier") or ""
    price = price_of(model)
    rates = price and price.at(_count(usage, "prompt_tokens"), tier=str(tier))
    dollars = None
    if rates:
        dollars = _dollars(rates, usage, extra.get("prompt_cache_ttl") == "1h")
    return _shape(usage, dollars, covered)


def estimated_cost(
    model: str,
    usage: Mapping[str, Any],
    when: datetime | None = None,
    covered: bool | None = None,
) -> dict[str, float]:
    """What ``usage`` of a model costs when only the tokens were written down.

    ``model`` is a selector (``provider/preset@variation``) or an API id. The
    tokens may come from many requests, so rates for long requests stay out.
    ``covered`` says whether a subscription pays; ``None`` asks the provider.
    """
    price = price_of(model)
    rates = price and price.at(when=when)
    dollars = _dollars(rates, usage, False) if rates else None
    if covered is None:
        covered = is_subscription(provider_of(model))
    return _shape(usage, dollars, covered)


def provider_of(model: str) -> str:
    """The provider a selector names, or ``""``."""
    return str(model or "").split("@", 1)[0].rpartition("/")[0].split("/", 1)[0]


__all__ = [
    "COST_FIELDS",
    "add_cost",
    "call_cost",
    "cost_fields",
    "estimated_cost",
    "identity",
    "no_cost",
    "provider_of",
    "selector_of",
]
