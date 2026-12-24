"""Every shipped model by provider and name.

The order within a provider is the order of recommendation; a provider starts with
its first model.
"""

from kohakuterrarium.llm.presets.shipped.build import SUCCESSOR, Body, Shelf
from kohakuterrarium.llm.presets.shipped.direct import (
    ANTHROPIC,
    DEEPSEEK,
    GEMINI,
    MIMO,
    MINIMAX,
    OPENAI,
    QWEN,
)
from kohakuterrarium.llm.presets.shipped.router import OPENROUTER
from kohakuterrarium.llm.presets.shipped.subscriptions import (
    CODEX,
    GLM_CODING,
    GROK,
    KIMI_CODE,
)

# The first provider here that can be used gives a fresh install its model.
SHELVES: dict[str, Shelf] = {
    "codex": CODEX,
    "openrouter": OPENROUTER,
    "anthropic": ANTHROPIC,
    "openai": OPENAI,
    "gemini": GEMINI,
    "mimo": MIMO,
    "kimi-code": KIMI_CODE,
    "glm-coding": GLM_CODING,
    "grok-subscription": GROK,
    "deepseek": DEEPSEEK,
    "qwen": QWEN,
    "minimax": MINIMAX,
}

PRESETS: dict[tuple[str, str], Body] = {
    (provider, name): body
    for provider, shelf in SHELVES.items()
    for name, body in shelf.items()
}


def is_offered(body: Body) -> bool:
    """Whether a preset is one to choose, and not only kept for old configs."""
    return SUCCESSOR not in body


def recommended(provider: str) -> list[str]:
    """The names of the models KT offers for ``provider``, the best start first."""
    shelf = SHELVES.get(provider, {})
    return [name for name, body in shelf.items() if is_offered(body)]


__all__ = ["PRESETS", "SHELVES", "is_offered", "recommended"]
