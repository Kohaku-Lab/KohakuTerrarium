"""What the makers of the models charge for tokens, in US dollars per million.

One table for every client: the session page, ktui, the history viewer and the
setup of a Gem ask it. Each maker's part says on which page its prices were read,
and when. A model that is not here has no known price.
"""

import re
from dataclasses import dataclass, replace
from datetime import date, datetime, timezone
from functools import lru_cache

from kohakuterrarium.llm.presets.aliases import ALIASES

READ_ON = "2026-12-25"
# A dated, "latest" or "preview" name of a model costs what the model costs.
_SAME_MODEL = re.compile(r"(-(latest|preview|thinking|\d{4}-\d\d-\d\d|\d{3,}))*")
# Service tiers that cost the listed price.
_USUAL_TIERS = frozenset({"", "auto", "default", "standard"})
_BRACKETS = re.compile(r"\[[^\]]*\]")


@dataclass(frozen=True)
class Rates:
    """Dollars per million tokens; ``None`` costs what plain input costs."""

    input: float
    output: float
    cached: float | None = None
    cache_write: float | None = None
    # Writing for the longer of two lifetimes: an hour at Anthropic, 12 at OpenAI.
    cache_write_long: float | None = None
    # Sound that the model hears, where that has a price of its own.
    audio: float | None = None

    def times(self, factor: float) -> "Rates":
        """These rates, each multiplied by ``factor``."""
        return Rates(
            *(
                None if rate is None else rate * factor
                for rate in (
                    self.input,
                    self.output,
                    self.cached,
                    self.cache_write,
                    self.cache_write_long,
                    self.audio,
                )
            )
        )


@dataclass(frozen=True)
class Price:
    """The rates of one model, and when other rates hold for it."""

    rates: Rates
    # A request with more input than ``long_above`` pays ``long`` for all of it.
    long: Rates | None = None
    long_above: int = 0
    # From the day ``later_from`` on, ``later`` replaces ``rates``.
    later: Rates | None = None
    later_from: date | None = None
    # Hours of a weekday (UTC, first and past the last) that cost twice as much.
    peak_hours: tuple[tuple[int, int], ...] = ()
    # What the "priority" service tier multiplies the rates with.
    priority: float | None = None
    source: str = ""
    read_on: str = READ_ON
    # Whether the user gave it, see ``own_prices``.
    is_own: bool = False

    def at(
        self, prompt: int = 0, *, tier: str = "", when: datetime | None = None
    ) -> Rates | None:
        """The rates of one request, or ``None`` when its tier has no known price."""
        when = (when or datetime.now(timezone.utc)).astimezone(timezone.utc)
        rates = self.rates
        if self.later and self.later_from and when.date() >= self.later_from:
            rates = self.later
        if self.long and prompt > self.long_above:
            rates = self.long
        if when.weekday() < 5 and any(a <= when.hour < b for a, b in self.peak_hours):
            rates = rates.times(2)
        if self.priority is None or tier in _USUAL_TIERS:
            return rates
        return rates.times(self.priority) if tier == "priority" else None


def _made_by(
    source: str, models: dict[str, Price | Rates], read_on: str = READ_ON
) -> dict[str, Price]:
    return {
        name: replace(
            price if isinstance(price, Price) else Price(price),
            source=source,
            read_on=read_on,
        )
        for name, price in models.items()
    }


def _claude(input_: float, cached: float, output: float) -> Rates:
    return Rates(input_, output, cached, input_ * 1.25, input_ * 2)


def _gpt(
    input_: float, cached: float, output: float, *, long: bool = True, write=False
) -> Price:
    """Over 272,000 tokens of input, input costs twice and output 1.5 times as much."""
    writes = (input_ * 1.25, input_ * 2.5) if write else ()
    rates = Rates(input_, output, cached, *writes)
    doubled = replace(rates.times(2), output=output * 1.5)
    return Price(
        rates,
        long=doubled if long else None,
        long_above=272_000 if long else 0,
        priority=2,
    )


def _grok(input_: float, cached: float, output: float) -> Price:
    rates = Rates(input_, output, cached)
    return Price(rates, long=rates.times(2), long_above=199_999)


_GEMINI_FLASH = Price(
    Rates(0.75, 3.75, 0.075),
    later=Rates(1.5, 7.5, 0.15),
    later_from=date(2027, 1, 1),
)
_DEEPSEEK_PEAK = ((1, 4), (6, 10))

PRICES: dict[str, Price] = {
    **_made_by(
        "https://platform.claude.com/docs/en/about-claude/pricing",
        {
            "claude-fable-5-2": _claude(8, 0.2, 40),
            "claude-fable-5-1": _claude(10, 0.25, 50),
            "claude-fable-5": _claude(10, 1, 50),
            "claude-opus-5-6": _claude(4, 0.2, 20),
            "claude-opus-5-5": _claude(4, 0.2, 20),
            "claude-opus-5": _claude(5, 0.5, 25),
            "claude-opus-4-8": _claude(5, 0.5, 25),
            "claude-opus-4-7": _claude(5, 0.5, 25),
            "claude-opus-4-6": _claude(5, 0.5, 25),
            "claude-opus-4-5": _claude(5, 0.5, 25),
            "claude-opus-4-1": _claude(15, 1.5, 75),
            "claude-sonnet-5-6": _claude(2, 0.1, 10),
            "claude-sonnet-5-5": _claude(2, 0.1, 10),
            "claude-sonnet-5": _claude(2, 0.2, 10),
            "claude-sonnet-4-6": _claude(3, 0.3, 15),
            "claude-sonnet-4-5": _claude(3, 0.3, 15),
            "claude-haiku-5-5": Price(
                _claude(0.1, 0.01, 0.5),
                long=_claude(0.5, 0.05, 2.5),
                long_above=100_000,
            ),
            "claude-haiku-4-5": _claude(1, 0.1, 5),
        },
    ),
    **_made_by(
        "https://developers.openai.com/api/docs/pricing",
        {
            "gpt-6.3-astra": _gpt(8, 0.4, 40, write=True),
            "gpt-6.2-astra": _gpt(8, 0.4, 40, write=True),
            "gpt-6-astra": _gpt(10, 1, 50, write=True),
            "gpt-6.2-sol": _gpt(2, 0.1, 10, write=True),
            "gpt-6.1-sol": _gpt(2, 0.1, 10, write=True),
            "gpt-6-sol": _gpt(2, 0.2, 10, write=True),
            "gpt-6.1-terra": _gpt(1, 0.05, 5, write=True),
            "gpt-6-luna": _gpt(0.1, 0.01, 0.5, write=True),
            "gpt-5.6-sol": _gpt(5, 0.5, 30, write=True),
            "gpt-5.6-terra": _gpt(2, 0.2, 12, write=True),
            "gpt-5.6-luna": _gpt(0.2, 0.02, 1.2, write=True),
            "gpt-5.5": _gpt(5, 0.5, 30),
            "gpt-5.4": _gpt(2.5, 0.25, 15),
            "gpt-5.4-mini": _gpt(0.75, 0.075, 4.5, long=False),
            "gpt-5.4-nano": _gpt(0.2, 0.02, 1.25, long=False),
            "gpt-5.2": _gpt(1.75, 0.175, 14, long=False),
            "gpt-5.1": _gpt(1.25, 0.125, 10, long=False),
            "gpt-4o": _gpt(2.5, 1.25, 10, long=False),
            "gpt-4o-mini": _gpt(0.15, 0.075, 0.6, long=False),
        },
    ),
    **_made_by(
        "https://aistudio.google.com/docs/pricing",
        {
            "gemini-4-carbon": Rates(4, 20, 0.2),
            # Its requests go to Carbon, at the rates of Carbon.
            "gemini-4-argon": Rates(4, 20, 0.2),
            "gemini-4-neon": Rates(3, 15, 0.15),
            "gemini-helium": Rates(1.5, 7.5, 0.075),
            "gemini-4-hydrogen": Rates(1.5, 7.5, 0.075),
            "gemini-3.8-flash": _GEMINI_FLASH,
            "gemini-3.6-flash": _GEMINI_FLASH,
            "gemini-3.5-flash-lite": Rates(0.3, 2.5, 0.03),
            "gemini-3.1-pro": Price(
                Rates(2, 12, 0.2), long=Rates(4, 18, 0.4), long_above=200_000
            ),
            "gemini-3.1-flash-lite": Rates(0.25, 1.5, 0.025, audio=0.5),
            "gemini-3-flash": Rates(0.5, 3, 0.05, audio=1),
        },
    ),
    **_made_by(
        "https://docs.grok.com/developers/models",
        {
            "grok-4.7": _grok(2, 0.5, 6),
            "grok-4.6": _grok(2, 0.5, 6),
            "grok-4.5": _grok(2, 0.3, 6),
            "grok-4.3": _grok(1.25, 0.2, 2.5),
        },
    ),
    **_made_by(
        "https://api-docs.deepseek.com/quick_start/pricing",
        {
            name: Price(rates, peak_hours=_DEEPSEEK_PEAK)
            for name, rates in {
                "deepseek-flash": Rates(0.15, 0.6, 0.003),
                "deepseek-v4.1-flash": Rates(0.15, 0.6, 0.003),
                "deepseek-v4-flash": Rates(0.15, 0.6, 0.003),
                "deepseek-v4-pro": Rates(0.66, 1.98, 0.022),
            }.items()
        },
    ),
    # A version with a price of its own at OpenRouter.
    "deepseek-v4.1-flash-1214": Price(
        Rates(0.02, 0.1, 0.018),
        source="https://openrouter.ai/deepseek/deepseek-v4.1-flash-1214",
        read_on="2026-12-24",
    ),
    **_made_by(
        "https://docs.z.ai/guides/overview/pricing",
        {
            "glm-5.4": Rates(1.4, 4.4, 0.26),
            "glm-5.3": Rates(1.4, 4.4, 0.26),
            "glm-5.3-flash": Rates(0.15, 0.5, 0.03),
            "glm-5.2": Rates(1.4, 4.4, 0.26),
        },
    ),
    **_made_by(
        "https://platform.minimax.io/docs/guides/pricing-paygo",
        {
            "minimax-m4": Rates(0.8, 3.1, 0.05),
            "minimax-m3.1-flash": Rates(0.15, 0.6, 0.015),
            "minimax-m3": Price(
                Rates(0.3, 1.2, 0.06), long=Rates(0.6, 2.4, 0.12), long_above=512_000
            ),
        },
    ),
    **_made_by(
        "https://www.alibabacloud.com/help/en/model-studio/model-pricing",
        {
            "qwen4-max": Rates(1.5, 4.5, 0.15, 1.875),
            "qwen3.8-max": Rates(2, 6, 0.2, 2.5),
            "qwen3.8-flash": Rates(0.15, 0.47, 0.015, 0.1875),
            "qwen3.7-max": Rates(2.5, 7.5, 0.25, 3.125),
            "qwen3.7-plus": Price(
                Rates(0.4, 1.6, 0.04, 0.5),
                long=Rates(1.2, 4.8, 0.12, 1.5),
                long_above=256_000,
            ),
        },
    ),
    **_made_by(
        "https://docs.mistral.ai/inference/pricing",
        {
            "mistral-5-flash": Rates(0.21, 0.6, 0.025),
            "mistral-5-nano": Rates(0.105, 0.3, 0.0125),
            "mistral-large-4-0": Rates(0.7, 2.1, 0.07),
            "mistral-small-2603": Rates(0.15, 0.6),
            "ministral-14b-2512": Rates(0.2, 0.2),
            "ministral-8b-2512": Rates(0.15, 0.15),
        },
    ),
    **_made_by(
        "https://dev.meta.ai/products/meta-model-api",
        {
            "muse-ember-1.1": Rates(0.07, 0.35, 0.002),
            "muse-ember": Price(
                Rates(0.1, 0.5, 0.004), long=Rates(0.3, 1.5, 0.012), long_above=200_000
            ),
        },
    ),
    # Models that turn text into vectors: only what is sent costs.
    **_made_by(
        "https://developers.openai.com/api/docs/pricing",
        {
            "text-embedding-3-small": Rates(0.02, 0),
            "text-embedding-3-large": Rates(0.13, 0),
            "text-embedding-ada-002": Rates(0.1, 0),
        },
        "2026-12-25",
    ),
    **_made_by(
        "https://docs.mistral.ai/inference/pricing",
        {"mistral-embed": Rates(0.1, 0), "codestral-embed": Rates(0.15, 0)},
        "2026-12-25",
    ),
    **_made_by(
        "https://docs.voyageai.com/docs/pricing",
        {
            "voyage-4-large": Rates(0.12, 0),
            "voyage-4": Rates(0.06, 0),
            "voyage-4-lite": Rates(0.02, 0),
            "voyage-3.5": Rates(0.06, 0),
            "voyage-code-3": Rates(0.18, 0),
        },
        "2026-12-25",
    ),
    # The scripted model of the demo mode.
    "demo": Price(Rates(0, 0)),
}


def _key(name: str) -> str:
    return name.replace(".", "-")


_BY_KEY = {_key(name): price for name, price in PRICES.items()}
# Claude Code calls the newest model of a family by the family's name alone.
_NEWEST = {name: ALIASES[name][1] for name in ("fable", "opus", "sonnet", "haiku")}


def bare_model(model: str) -> str:
    """The model in ``provider/maker/model@variation`` or ``model:route``."""
    name = _BRACKETS.sub("", str(model or "")).split("@", 1)[0]
    return name.rpartition("/")[2].split(":", 1)[0].strip().lower()


@lru_cache(maxsize=512)
def price_of(model: str) -> Price | None:
    """The price of ``model``, by its API id or the name of its preset.

    Dots and hyphens are the same, since makers and presets differ in them. A
    sibling with another name (``-pro``, ``-mini``) is another model.
    """
    bare = bare_model(model)
    name = _key(_NEWEST.get(bare, bare))
    best = max(
        (
            key
            for key in _BY_KEY
            if name.startswith(key) and _SAME_MODEL.fullmatch(name[len(key) :])
        ),
        key=len,
        default=None,
    )
    return _BY_KEY[best] if best else None


__all__ = ["PRICES", "Price", "Rates", "bare_model", "price_of"]
