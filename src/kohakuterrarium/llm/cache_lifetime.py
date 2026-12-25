"""How long a provider has the beginning of the last request in its cache.

The tables hold seconds: the longest time the provider's documentation names for
the setting that KT sends, which is its default where the user chose none. A
``*_lifetime`` tells when the cache is gone for sure, a ``*_promise`` until when it is
there for sure; that one is ``None`` where the documentation says no such time and 0
where a new message finds nothing.
"""

from typing import Any

from kohakuterrarium.llm.anthropic.models import drops_thinking
from kohakuterrarium.llm.responses.models import gpt_version

MINUTE = 60.0
HOUR = 60 * MINUTE

# The provider keeps a cache and names no time, or nothing is known of it.
UNSTATED = 24 * HOUR

# Claude, by ``prompt_cache_ttl``.
ANTHROPIC = {"5m": 5 * MINUTE, "1h": HOUR}
ANTHROPIC_DEFAULT = "5m"

# GPT-5.6 and later, by ``prompt_cache_options.ttl``.
OPENAI = {"30m": 30 * MINUTE, "12h": 12 * HOUR}
OPENAI_DEFAULT = "30m"
OPENAI_SINCE = (5, 6)

# Earlier GPT models, by ``prompt_cache_retention``.
OPENAI_EARLIER = {"24h": 24 * HOUR, "in_memory": HOUR}
OPENAI_EARLIER_DEFAULT = "24h"


def anthropic_lifetime(extra: dict[str, Any]) -> float:
    """The time for a Claude model, 0 when the user turned caching off."""
    if extra.get("disable_prompt_caching"):
        return 0.0
    chosen = str(extra.get("prompt_cache_ttl"))
    return ANTHROPIC.get(chosen, ANTHROPIC[ANTHROPIC_DEFAULT])


def openai_lifetime(model: str | None, extra: dict[str, Any]) -> float:
    """The time for ``model`` at OpenAI or a service that passes it on."""
    version = gpt_version(model)
    if version is None:
        return UNSTATED
    if version < OPENAI_SINCE:
        chosen = str(extra.get("prompt_cache_retention"))
        return OPENAI_EARLIER.get(chosen, OPENAI_EARLIER[OPENAI_EARLIER_DEFAULT])
    chosen = _ttl(extra.get("prompt_cache_options"))
    return OPENAI.get(chosen, OPENAI[OPENAI_DEFAULT])


def anthropic_promise(model: str | None, extra: dict[str, Any]) -> float:
    """The time in which a new user message finds all before it in Claude's cache."""
    if drops_thinking(model) and _thinks(extra):
        return 0.0
    return anthropic_lifetime(extra)


def openai_promise(model: str | None, extra: dict[str, Any]) -> float | None:
    """The shortest time that OpenAI names for ``model``: GPT-5.6 and later have one."""
    version = gpt_version(model)
    if version is None or version < OPENAI_SINCE:
        return None
    return openai_lifetime(model, extra)


def lasts_longer(
    model: str | None, extra: dict[str, Any], promised: float | None = None
) -> bool:
    """Whether the cache has the longer lifetime, which costs more to write.

    The settings of a request say so, or the time that a provider ``promised``.
    """
    if gpt_version(model) is not None:
        chosen = _ttl(extra.get("prompt_cache_options"))
        return OPENAI.get(chosen, 0) > OPENAI[OPENAI_DEFAULT]
    usual = ANTHROPIC[ANTHROPIC_DEFAULT]
    if (promised or 0) > usual:
        return True
    chosen = (str(extra.get("prompt_cache_ttl")), _ttl(extra.get("cache_control")))
    return any(ANTHROPIC.get(ttl, 0) > usual for ttl in chosen)


def _ttl(options: Any) -> str:
    return str(options.get("ttl")) if isinstance(options, dict) else ""


def _thinks(extra: dict[str, Any]) -> bool:
    """Whether the settings of a request turn thinking on."""
    for name in ("thinking", "reasoning"):
        chosen = extra.get(name)
        if isinstance(chosen, dict) and chosen.get("type") != "disabled":
            return True
    return False
