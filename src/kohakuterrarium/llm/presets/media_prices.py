"""What the makers charge for pictures and videos, in US dollars.

A picture costs the same each, or by the tokens the service counted for it; a video
costs by its seconds. A model that is not here has no known price.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any

from kohakuterrarium.llm.presets.prices import bare_model

READ_ON = "2026-12-25"
_MILLION = 1_000_000


@dataclass(frozen=True)
class MediaPrice:
    """The price of one model; what is ``None`` is not how it is charged."""

    picture: float | None = None
    second: float | None = None
    # Dollars per million tokens of the request's text, its pictures and the answer.
    tokens: tuple[float, float, float] | None = None
    source: str = ""
    read_on: str = READ_ON

    def dollars(
        self, pictures: int, seconds: float, usage: Mapping[str, Any]
    ) -> float | None:
        """What a request cost, or ``None`` when not enough is known of it."""
        if self.picture is not None and pictures:
            return self.picture * pictures
        if self.second is not None and seconds:
            return self.second * seconds
        answered = _count(usage, "output_tokens")
        if self.tokens is None or not answered:
            return None
        parts = usage.get("input_tokens_details")
        shown = _count(parts, "image_tokens") if isinstance(parts, Mapping) else 0
        text = max(0, _count(usage, "input_tokens") - shown)
        counts = (text, shown, answered)
        return sum(n * rate for n, rate in zip(counts, self.tokens)) / _MILLION


def _count(usage: Mapping[str, Any], name: str) -> int:
    value = usage.get(name)
    return value if type(value) is int and value > 0 else 0


def _made_by(source: str, models: dict[str, MediaPrice]) -> dict[str, MediaPrice]:
    return {name: replace(price, source=source) for name, price in models.items()}


_GPT_IMAGE = MediaPrice(tokens=(5, 8, 30))

MEDIA_PRICES: dict[str, MediaPrice] = {
    **_made_by(
        "https://developers.openai.com/api/docs/pricing",
        {
            "gpt-image-2": _GPT_IMAGE,
            "gpt-image-2.5-flare": _GPT_IMAGE,
            "gpt-image-2.5-sunburst": _GPT_IMAGE,
            "gpt-image-2.6-flare": _GPT_IMAGE,
            "gpt-image-2.6-sunburst": _GPT_IMAGE,
        },
    ),
    **_made_by(
        "https://docs.grok.com/developers/models",
        {
            "grok-imagine-image": MediaPrice(picture=0.02),
            "grok-imagine-image-2.0": MediaPrice(picture=0.04),
            "grok-imagine-video": MediaPrice(second=0.05),
            "grok-imagine-video-1.5": MediaPrice(second=0.08),
            "grok-imagine-video-1.5-lite": MediaPrice(second=0.02),
        },
    ),
}


def media_price_of(model: str) -> MediaPrice | None:
    """The price of a model that makes pictures or videos, by its API id."""
    return MEDIA_PRICES.get(bare_model(model))


__all__ = ["MEDIA_PRICES", "MediaPrice", "media_price_of"]
