"""The price of a model, as clients show it."""

from typing import Any

from kohakuterrarium.llm.cost import provider_of
from kohakuterrarium.llm.presets.own_prices import known_price
from kohakuterrarium.llm.presets.prices import Rates
from kohakuterrarium.llm.profiles.backends import is_subscription
from kohakuterrarium.llm.profiles.resolve import get_profile


def _rates(rates: Rates) -> dict[str, float | None]:
    shown = {
        "input": rates.input,
        "cached": rates.cached,
        "cache_write": rates.cache_write,
        "output": rates.output,
    }
    return {name: rate and round(rate, 6) for name, rate in shown.items()}


def model_price(selector: str) -> dict[str, Any]:
    """Dollars per million tokens of ``selector``, a preset or a model id.

    ``price`` is ``None`` for a model without a known price. ``long`` holds the
    rates of a request with more input than ``long_above`` tokens. ``own`` says that the
    user gave the price.
    """
    try:
        profile = get_profile(selector)
    except ValueError:
        profile = None
    model = profile.model if profile else selector
    provider = profile.provider if profile else provider_of(selector)
    price = known_price(model, provider, profile.name if profile else "")
    now = price.at() if price else None
    return {
        "model": model,
        "provider": provider,
        "subscription": is_subscription(provider),
        "price": _rates(now) if now else None,
        "own": price is not None and price.is_own,
        "long": _rates(price.long) if price and price.long else None,
        "long_above": price.long_above if price else 0,
        "source": price.source if price else "",
        "read_on": price.read_on if price else "",
    }


__all__ = ["model_price"]
