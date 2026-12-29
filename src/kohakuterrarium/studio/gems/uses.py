"""What a Gem has used, and what it uses in a month."""

import time
from datetime import datetime
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.cost import selector_of
from kohakuterrarium.llm.profiles.background import small_preset
from kohakuterrarium.llm.profiles.resolve import get_default_model
from kohakuterrarium.llm.profiles.types import ModelIdentity
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.studio.gems.host import earlier
from kohakuterrarium.studio.gems.host.gem import LivingGem
from kohakuterrarium.studio.gems.rhythm import month
from kohakuterrarium.studio.identity.llm.prices import model_price
from kohakuterrarium.studio.identity.llm.profiles import get_preset_definition
from kohakuterrarium.studio.usage.recorded import Used
from kohakuterrarium.studio.usage.spent import Session, Sum, spent

# So many of its last days say what a month is like.
LOOKS_BACK_DAYS = 14
_DAY_S = 86400


def its_own(gem: LivingGem, days: int) -> list[tuple[Session, Used]]:
    """What its session and those it started used in the last ``days`` (blocks)."""
    now = datetime.now().astimezone()
    return spent(gem.reach.session_dirs, now, days, started_by=gem.gem.id).rows


def a_month(gem: LivingGem | None, model: str) -> dict[str, Any]:
    """What each rhythm uses in a month with ``model``, empty for the one it has (blocks).

    ``rhythms`` has ``tokens`` and ``usd`` by rhythm, the latter None where a
    subscription pays or the price is not known. ``measured``: by its own last days.
    """
    model = model or _model_of(gem) or get_default_model()
    known = model_price(model) if model else {"subscription": False, "price": None}
    price = None if known["subscription"] else known["price"]
    rhythms = _measured(gem, model, price) if gem is not None else None
    return {
        "model": model,
        "subscription": known["subscription"],
        "measured": rhythms is not None,
        "rhythms": rhythms or month.guessed(price),
    }


def beside(gem: LivingGem | None, model: str) -> dict[str, Any]:
    """The ``model`` that remembers earlier things beside one that works with ``model``,
    empty for the one it has (blocks). ``why``: ``chosen`` by the user, a ``small`` one
    of the same service, or its ``own`` for want of that.
    """
    if gem is not None and (chosen := earlier.model_of(gem.session.creature)):
        return {"model": chosen, "why": "chosen"}
    model = model or _model_of(gem) or get_default_model()
    provider, _, name = model.partition("@")[0].partition("/")
    preset = get_preset_definition(name, provider) if name else None
    if preset is None:
        return {"model": model, "why": "own"}
    own = ModelIdentity(provider=provider, preset=name, model=preset.model)
    small = small_preset(own)
    is_other = small not in ("", f"{provider}/{name}")
    if is_other:
        return {"model": small, "why": "small"}
    return {"model": model, "why": "own"}


def _model_of(gem: LivingGem | None) -> str:
    """The model its creature has by its own config."""
    creature = gem.session.creature if gem is not None else None
    if creature is None or gem.session.model.chosen:
        return ""
    return selector_of(creature.agent.llm)


def _measured(
    gem: LivingGem, model: str, price: dict[str, float | None] | None
) -> dict[str, Any] | None:
    """None as long as there is too little to go by."""
    state = gem.gem.state
    days = min(LOOKS_BACK_DAYS, (gem.now() - state.created) / _DAY_S)
    since = gem.now() - days * _DAY_S
    entries = gem.folder.diary.page(1000)
    wakes = [e for e in entries if e["started"] >= since and e["outcome"] == "done"]
    if len(wakes) < month.ENOUGH_WAKES or days < month.ENOUGH_DAYS:
        return None
    start = time.time() - days * _DAY_S
    rows = [row for row in its_own(gem, LOOKS_BACK_DAYS + 1) if row[1].at >= start]
    total = Sum()
    for _session, used in rows:
        total.add(used)
    if not total.tokens:
        return None
    home = normalize_session_stem(Path(state.session_path))
    usd = None
    if price:
        usd = sum(_dollars(u, s.name == home, model, price) for s, u in rows)
    return month.measured(gem.gem.settings.rhythm, total.tokens, usd, days)


def _dollars(
    used: Used, is_own: bool, model: str, price: dict[str, float | None]
) -> float:
    """What was paid for it; its own turns count as with ``model``."""
    if is_own and used.model != model:
        fresh = max(0, used.tokens_in - used.cached)
        return month.Use(fresh, used.cached, used.tokens_out).cost(price)
    return used.costs["cost_usd"] - used.costs["covered_usd"]


__all__ = ["a_month", "beside", "its_own"]
