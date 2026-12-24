"""Short names of models, and the names presets had before."""

from kohakuterrarium.llm.presets.shipped.retired import RETIRED
from kohakuterrarium.llm.presets.shipped.shelf import PRESETS

ALIASES: dict[str, tuple[str, str]] = {
    "gpt6": ("codex", "gpt-6.3-astra"),
    "astra": ("codex", "gpt-6.3-astra"),
    "sol": ("codex", "gpt-6.2-sol"),
    "terra": ("codex", "gpt-6.1-terra"),
    "luna": ("codex", "gpt-6-luna"),
    "claude": ("anthropic", "claude-sonnet-5.6"),
    "claude-sonnet": ("anthropic", "claude-sonnet-5.6"),
    "claude-opus": ("anthropic", "claude-opus-5.6"),
    "claude-haiku": ("anthropic", "claude-haiku-5.5"),
    "claude-fable": ("anthropic", "claude-fable-5.2"),
    "sonnet": ("anthropic", "claude-sonnet-5.6"),
    "opus": ("anthropic", "claude-opus-5.6"),
    "haiku": ("anthropic", "claude-haiku-5.5"),
    "fable": ("anthropic", "claude-fable-5.2"),
    "gemini": ("gemini", "gemini-helium"),
    "gemini-pro": ("gemini", "gemini-4-carbon"),
    "gemini-flash": ("gemini", "gemini-3.8-flash"),
    "gemini-lite": ("gemini", "gemini-3.5-flash-lite"),
    "gemini-carbon": ("gemini", "gemini-4-carbon"),
    "helium": ("gemini", "gemini-helium"),
    "neon": ("gemini", "gemini-4-neon"),
    "carbon": ("gemini", "gemini-4-carbon"),
    "argon": ("gemini", "gemini-4-carbon"),
    "muse": ("openrouter", "muse-ember-1.1"),
    "deepseek": ("openrouter", "deepseek-v4.1-flash-1214"),
    "gemma": ("openrouter", "gemma-4-31b"),
    "gemma-4": ("openrouter", "gemma-4-31b"),
    "hy": ("openrouter", "hy4"),
    "ripple": ("openrouter", "ripple-65b-preview"),
    "qwen": ("openrouter", "qwen4-max"),
    "qwen-max": ("openrouter", "qwen4-max"),
    "qwen-flash": ("openrouter", "qwen3.8-flash"),
    "qwen-coder": ("openrouter", "qwen4-max"),
    "kimi": ("openrouter", "kimi-k3.1-pro"),
    "kimi-coder": ("openrouter", "kimi-k3.1-pro"),
    "kimi-code": ("kimi-code", "kimi-for-coding"),
    "minimax": ("openrouter", "minimax-m4"),
    "mimo": ("mimo", "mimo-v2.6-pro"),
    # Several providers have these; the bare name means the one that had it first.
    "mimo-v2.6-pro": ("openrouter", "mimo-v2.6-pro"),
    "mimo-v2.6-flash": ("mimo", "mimo-v2.6-flash"),
    "minimax-m3.1-flash": ("openrouter", "minimax-m3.1-flash"),
    "qwen3.8-flash": ("openrouter", "qwen3.8-flash"),
    "glm-5.3-flash": ("glm-coding", "glm-5.3-flash"),
    "glm": ("openrouter", "glm-5.4"),
    "glm-code": ("glm-coding", "glm-5.4"),
    "glm-coding": ("glm-coding", "glm-5.4"),
    "grok": ("openrouter", "grok-4.7"),
    "grok-fast": ("openrouter", "grok-4.7"),
    "grok-code": ("openrouter", "grok-4.7"),
    "mistral": ("openrouter", "mistral-5-flash"),
    "mistral-large": ("openrouter", "mistral-large-4"),
    "mistral-medium": ("openrouter", "mistral-medium-3.5"),
    "mistral-small": ("openrouter", "mistral-5-nano"),
    "ministral": ("openrouter", "mistral-5-nano"),
    "devstral": ("openrouter", "mistral-5-flash"),
    "magistral": ("openrouter", "mistral-5-flash"),
    # Names of a version whose model is gone.
    "gpt4o": ("codex", "gpt-6.2-sol"),
    "gpt5": ("codex", "gpt-6.2-sol"),
    "gpt53": ("codex", "gpt-6.2-sol"),
    "gpt54": ("codex", "gpt-6.2-sol"),
    "gpt55": ("codex", "gpt-6.2-sol"),
    "gpt56": ("codex", "gpt-6.2-sol"),
}

# How a name once said which provider it is for.
_ROUTES: dict[str, tuple[str, ...]] = {
    "-or": ("openrouter",),
    "-api": ("openai",),
    "-direct": ("openai", "anthropic", "gemini", "mimo"),
    "-codex": ("codex",),
    "-coding": ("glm-coding",),
}
_ROUTER_PREFIX = "or-"


def _is_name(provider: str, name: str) -> bool:
    return (provider, name) in PRESETS or (provider, name) in RETIRED


def resolve_alias(name: str) -> tuple[str, str] | None:
    """The provider and preset that a short or earlier name means, if it is one."""
    if name in ALIASES:
        return ALIASES[name]
    if name.startswith(_ROUTER_PREFIX):
        bare = name.removeprefix(_ROUTER_PREFIX)
        return ("openrouter", bare) if _is_name("openrouter", bare) else None
    for route, providers in _ROUTES.items():
        bare = name.removesuffix(route)
        if bare != name:
            return next(((p, bare) for p in providers if _is_name(p, bare)), None)
    return None


def own_name(provider: str, name: str) -> str:
    """The preset of ``provider`` that ``name`` means there, else ``name``."""
    aliased = None if _is_name(provider, name) else resolve_alias(name)
    return aliased[1] if aliased and aliased[0] == provider else name


def resolve_retired(name: str, provider: str = "") -> list[tuple[str, str]]:
    """The models that a name of a gone one means now, at one or every provider."""
    return [
        (owner, successor)
        for (owner, old), successor in RETIRED.items()
        if old == name and (not provider or owner == provider)
    ]


__all__ = ["ALIASES", "own_name", "resolve_alias", "resolve_retired"]
