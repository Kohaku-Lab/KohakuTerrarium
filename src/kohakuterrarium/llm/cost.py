"""What tokens, pictures and videos cost: one shape for a call, a turn and a session.

The shape has numbers that add up over calls:

- ``cost_usd``: what everything with a known price cost by API
- ``covered_usd``: the part of it that a subscription pays
- ``covered_tokens``: tokens that a subscription pays, priced or not
- ``unpriced_tokens``: tokens of models without a known price
- ``pictures``, ``videos``: how many were made
- ``covered_media``: pictures and videos that a subscription pays, priced or not
- ``unpriced_media``: pictures and videos without a known price
"""

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from kohakuterrarium.llm.cache_lifetime import lasts_longer
from kohakuterrarium.llm.media.made import MediaMade
from kohakuterrarium.llm.presets.media_prices import media_price_of
from kohakuterrarium.llm.presets.own_prices import known_price
from kohakuterrarium.llm.presets.prices import Rates
from kohakuterrarium.llm.profiles.backends import is_subscription
from kohakuterrarium.llm.profiles.types import model_identity_for

COST_FIELDS = (
    "cost_usd",
    "covered_usd",
    "covered_tokens",
    "unpriced_tokens",
    "pictures",
    "videos",
    "covered_media",
    "unpriced_media",
)
_MILLION = 1_000_000
# Providers that say with each answer what it cost.
_TELL_DOLLARS = frozenset({"openrouter"})


def _number(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return max(0, value)


def _count(usage: Mapping[str, Any], *names: str) -> int:
    return int(next((n for name in names if (n := _number(usage.get(name)))), 0))


def no_cost() -> dict[str, float]:
    """The shape before anything was used."""
    return dict.fromkeys(COST_FIELDS, 0)


def cost_fields(record: Mapping[str, Any]) -> dict[str, float]:
    """The cost ``record`` carries, or ``{}`` when nobody worked it out."""
    if not any(record.get(name) is not None for name in COST_FIELDS):
        return {}
    return {name: _number(record.get(name)) for name in COST_FIELDS}


def paid_usd(cost: Mapping[str, float]) -> float:
    """The dollars that are paid for it, without what a subscription covers."""
    return cost["cost_usd"] - cost["covered_usd"]


def uncounted_for(llm: Any) -> str:
    """Why money for requests to ``llm`` cannot be counted: a ``subscription`` pays, or
    the ``price`` of the model is not known; empty when it can.
    """
    provider, model = identity(llm)
    return uncounted_by(provider, model)


def uncounted_by(provider: str, model: str) -> str:
    """The same for a model by its provider and its API id."""
    if not model:
        return ""
    if is_subscription(provider):
        return "subscription"
    if provider in _TELL_DOLLARS or known_price(model, provider) is not None:
        return ""
    return "price"


def is_covered(cost: Mapping[str, float]) -> bool:
    """Whether a subscription pays some of it."""
    return bool(cost.get("covered_tokens") or cost.get("covered_media"))


def is_unpriced(cost: Mapping[str, float]) -> bool:
    """Whether some of it has no known price."""
    return bool(cost.get("unpriced_tokens") or cost.get("unpriced_media"))


def made_media(cost: Mapping[str, float]) -> bool:
    """Whether pictures or videos are in it."""
    return bool(cost.get("pictures") or cost.get("videos"))


def add_cost(total: dict[str, Any], part: Mapping[str, Any]) -> None:
    """Add the cost ``part`` carries to ``total``."""
    for name, value in cost_fields(part).items():
        total[name] = (total.get(name) or 0) + value


def cached_in(usage: Mapping[str, Any]) -> tuple[int, int]:
    """Of the prompt of ``usage``, the tokens read from the cache and written to it."""
    prompt = _count(usage, "prompt_tokens")
    read = min(_count(usage, "cached_tokens", "cache_read_input_tokens"), prompt)
    written = _count(usage, "cache_creation_input_tokens", "cache_write_tokens")
    return read, min(written, prompt - read)


def _dollars(rates: Rates, usage: Mapping[str, Any], long_cache: bool) -> float:
    """Cached, cache-writing and audio tokens are part of ``prompt_tokens``."""
    prompt = _count(usage, "prompt_tokens")
    cached, written = cached_in(usage)
    write_rate = rates.cache_write
    if long_cache and rates.cache_write_long is not None:
        write_rate = rates.cache_write_long
    fresh = prompt - cached - written
    heard = min(_count(usage, "audio_tokens"), fresh)
    parts = (
        (fresh - heard, rates.input),
        (heard, rates.audio),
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
    return no_cost() | {
        "cost_usd": dollars or 0,
        "covered_usd": (dollars or 0) if covered else 0,
        "covered_tokens": tokens if covered else 0,
        "unpriced_tokens": tokens if dollars is None else 0,
    }


def media_cost(made: MediaMade, provider: str) -> dict[str, float]:
    """What pictures or videos cost; the dollars a service names itself are believed."""
    covered, count = is_subscription(provider), made.pictures + made.videos
    dollars, price = made.told_dollars, media_price_of(made.model)
    if dollars is None and price is not None:
        dollars = price.dollars(made.pictures, made.seconds, made.usage)
    return no_cost() | {
        "cost_usd": dollars or 0,
        "covered_usd": (dollars or 0) if covered else 0,
        "pictures": made.pictures,
        "videos": made.videos,
        "covered_media": count if covered else 0,
        "unpriced_media": count if dollars is None else 0,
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
    price = known_price(model, provider, model_identity_for(llm).preset or "")
    rates = price and price.at(
        _count(usage, "context_used", "prompt_tokens"), tier=str(tier)
    )
    dollars = None
    if rates:
        promise = getattr(llm, "cache_promise", None)
        promised = promise() if callable(promise) else None
        dollars = _dollars(rates, usage, lasts_longer(model, extra, promised))
    return _shape(usage, dollars, covered)


def estimated_cost(
    model: str,
    usage: Mapping[str, Any],
    when: datetime | None = None,
    covered: bool | None = None,
    selector: str = "",
) -> dict[str, float]:
    """What ``usage`` of a model costs when only the tokens were written down.

    ``model`` is a selector (``provider/preset@variation``) or an API id. The
    tokens may come from many requests, so rates for long requests stay out.
    ``covered`` says whether a subscription pays; ``None`` asks the provider.
    ``selector`` tells apart models of one id that the user gave different prices.
    """
    preset = selector.partition("/")[2]
    price = known_price(model, provider_of(selector), preset)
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
    "cached_in",
    "call_cost",
    "cost_fields",
    "estimated_cost",
    "identity",
    "is_covered",
    "is_unpriced",
    "made_media",
    "media_cost",
    "no_cost",
    "paid_usd",
    "provider_of",
    "selector_of",
    "uncounted_by",
    "uncounted_for",
]
