"""The prices that the user gave to models, and what holds where one has none.

A preset holds its price in ``price``. On a worker those of its host count too.
"""

import hashlib
import json

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.llm.presets.prices import Price, Rates, price_of
from kohakuterrarium.llm.presets.store import load_presets, remote_presets
from kohakuterrarium.llm.profiles.backends import in_snapshot, profiles_path
from kohakuterrarium.llm.profiles.types import LLMPreset
from kohakuterrarium.utils.file.parsed import ParsedFile

# By provider and by the name or the model id of a preset; the provider "" is any.
_Table = dict[tuple[str, str], Price]


def _named(model: str) -> str:
    """A name or id as it is compared: without a variation, dots like hyphens."""
    return str(model or "").split("@", 1)[0].strip().lower().replace(".", "-")


def _table(presets: dict[tuple[str, str], LLMPreset]) -> _Table:
    priced = [preset for preset in presets.values() if preset.price is not None]
    prices = [Price(Rates(**one.price), read_on="", is_own=True) for one in priced]
    table: _Table = {}
    for field in ("name", "model"):
        for preset, price in zip(priced, prices):
            name = _named(getattr(preset, field))
            table.setdefault((preset.provider.lower(), name), price)
            table.setdefault(("", name), price)
    return table


def _in_file() -> _Table:
    return _table(load_presets(include_remote=False))


_kept = ParsedFile(lambda _text: _in_file())


def _all() -> _Table:
    try:
        saved = _in_file() if in_snapshot() else _kept.read(profiles_path())
    except (OSError, ConfigError, ValueError):
        saved = {}
    return {**_table(remote_presets()), **saved}


def known_price(model: str, provider: str = "", preset: str = "") -> Price | None:
    """The price of ``model``: the one the user gave, else the one of its maker.

    ``model`` is an API id or a selector ``provider/preset@variation``. Without a
    provider a price of the user's counts only where the maker's is not known.
    """
    table = _all()
    if not table:
        return price_of(model)
    name, tries = _named(model), []
    if provider:
        tries = [(provider.lower(), _named(preset)), (provider.lower(), name)]
    head, _, rest = name.partition("/")
    if rest:
        tries.append((head, rest))
    own = next((table[key] for key in tries if key in table), None)
    if own is not None or provider:
        return own or price_of(model)
    return price_of(model) or table.get(("", name))


def own_prices_mark() -> str:
    """Another text whenever the user's prices are others; empty without any."""
    table = _all()
    rows = sorted([*key, repr(price.rates)] for key, price in table.items())
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()[:16] if rows else ""


__all__ = ["known_price", "own_prices_mark"]
