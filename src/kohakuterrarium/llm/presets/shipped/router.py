"""Models behind OpenRouter, which lists all it has with their limits and levels.

A preset is here to be offered first, to keep a setting the list does not name, or
because configs name it.
"""

from typing import Any

from kohakuterrarium.llm.presets.groups import GPT_MODES, OPENAI_EFFORT, ROUTER_SWITCH
from kohakuterrarium.llm.presets.shipped.build import Body, Shelf, routed

_1M = 1_048_576
_ALL = "low medium high xhigh max"
_UNSTATED = "off low medium high"


def _claude(model: str, start: str, names: str = _ALL, **rest: Any) -> Body:
    """Claude keeps a cache only when the request asks for it."""
    cache = {"cache_control": {"type": "ephemeral"}}
    return routed(
        f"anthropic/{model}", 1_000_000, 128_000, names, start, body=cache, **rest
    )


def _gpt(model: str, names: str, start: str = "medium", **rest: Any) -> Body:
    return routed(f"openai/{model}", 1_050_000, 128_000, names, start, **rest)


def _gemini(model: str, names: str, start: str, **rest: Any) -> Body:
    return routed(f"google/{model}", _1M, 65_536, names, start, **rest)


OFFERED: Shelf = {
    "deepseek-v4.1-flash-1214": routed(
        "deepseek/deepseek-v4.1-flash-1214",
        _1M,
        131_072,
        "off low high max",
        "high",
        small=True,
    ),
    "gemini-helium": _gemini(
        "gemini-helium", "minimal low medium high xhigh", "medium"
    ),
    "claude-sonnet-5.6": _claude("claude-sonnet-5.6", "medium"),
    "gpt-6.2-sol": _gpt("gpt-6.2-sol", _ALL),
    "claude-opus-5.6": _claude("claude-opus-5.6", "medium"),
    "claude-fable-5.2": _claude("claude-fable-5.2", "high"),
    "claude-haiku-5.5": _claude(
        "claude-haiku-5.5", "medium", f"off {_ALL}", small=True
    ),
    "gpt-6.3-astra": _gpt("gpt-6.3-astra", _ALL),
    "gpt-6.1-terra": _gpt("gpt-6.1-terra", f"off {_ALL}"),
    "gpt-6-luna": _gpt("gpt-6-luna", f"off {_ALL}", small=True),
    "gemini-4-neon": _gemini("gemini-4-neon", "low medium high xhigh", "medium"),
    "gemini-4-carbon": _gemini("gemini-4-carbon", "low medium high", "medium"),
    "gemini-4-hydrogen": _gemini(
        "gemini-4-hydrogen", "low medium high xhigh", "medium"
    ),
    "gemini-3.8-flash": _gemini("gemini-3.8-flash", "low medium high", "high"),
    "gemini-3.5-flash-lite": _gemini(
        "gemini-3.5-flash-lite", "minimal low medium high", "high", small=True
    ),
    "glm-5.4": routed("z-ai/glm-5.4", _1M, 131_072, "low high max", "max"),
    "glm-5.3-flash": routed(
        "z-ai/glm-5.3-flash", _1M, 131_072, "low high max", "max", small=True
    ),
    "kimi-k3.1-pro": routed(
        "moonshotai/kimi-k3.1-pro", _1M, 131_072, "off low high max", "max"
    ),
    "minimax-m4": routed("minimax/minimax-m4", _1M, 131_072, _ALL, "max"),
    "minimax-m3.1-flash": routed(
        "minimax/minimax-m3.1-flash", _1M, 131_072, _ALL, "max", small=True
    ),
    "qwen4-max": routed(
        "qwen/qwen4-max", 1_000_000, 131_072, "off low high xhigh", "high"
    ),
    "qwen3.8-flash": routed(
        "qwen/qwen3.8-flash", 1_000_000, 131_072, _UNSTATED, "high", small=True
    ),
    "grok-4.7": routed(
        "x-ai/grok-4.7", 500_000, 450_000, "low medium high xhigh", "high"
    ),
    "mimo-v2.6-pro": routed("xiaomi/mimo-v2.6-pro", _1M, 131_072, ROUTER_SWITCH),
    "mimo-v2.6-flash": routed(
        "xiaomi/mimo-v2.6-flash", _1M, 131_072, ROUTER_SWITCH, small=True
    ),
    "mistral-5-flash": routed(
        "mistralai/mistral-5-flash", _1M, 262_144, "low high max", "high"
    ),
    "mistral-5-nano": routed(
        "mistralai/mistral-5-nano", _1M, 262_144, "low high max", "high", small=True
    ),
    "muse-ember-1.1": routed(
        "meta/muse-ember-1.1", _1M, 131_072, f"minimal {_ALL}", "max", small=True
    ),
    "nano-banana-3": routed("google/gemini-nano-banana-3", 131_072, 65_536),
}


def _kept(instead: str, model: str, *facts: Any, **rest: Any) -> Body:
    return routed(model, *facts, instead=instead, **rest)


_PRO = {"groups": {"mode": GPT_MODES}}

KEPT: Shelf = {
    "claude-fable-5.1": _claude("claude-fable-5.1", "high", instead="claude-fable-5.2"),
    "claude-fable-5": _claude("claude-fable-5", "high", instead="claude-fable-5.2"),
    "claude-opus-5.5": _claude("claude-opus-5.5", "medium", instead="claude-opus-5.6"),
    "claude-sonnet-5.5": _claude(
        "claude-sonnet-5.5", "high", instead="claude-sonnet-5.6"
    ),
    "claude-sonnet-5": _claude(
        "claude-sonnet-5", "high", f"off {_ALL}", instead="claude-sonnet-5.6"
    ),
    "claude-haiku-4.5": routed(
        "anthropic/claude-haiku-4.5",
        200_000,
        64_000,
        body={"cache_control": {"type": "ephemeral"}},
        groups={
            "reasoning": {
                "off": {"extra_body.reasoning.enabled": False},
                **{
                    level: {
                        "extra_body.reasoning.enabled": True,
                        OPENAI_EFFORT: level,
                    }
                    for level in ("low", "medium", "high")
                },
            }
        },
        instead="claude-haiku-5.5",
    ),
    "gpt-6.1-sol": _gpt("gpt-6.1-sol", _ALL, instead="gpt-6.2-sol"),
    "gpt-6-sol": _gpt("gpt-6-sol", f"off {_ALL}", instead="gpt-6.2-sol"),
    "gpt-6-astra": _gpt("gpt-6-astra", _ALL, instead="gpt-6.3-astra"),
    "gpt-5.6-sol": _gpt(
        "gpt-5.6-sol", f"off {_ALL}", "high", instead="gpt-6.2-sol", **_PRO
    ),
    "gpt-5.6-terra": _gpt(
        "gpt-5.6-terra", f"off {_ALL}", "high", instead="gpt-6.1-terra", **_PRO
    ),
    "gpt-5.6-luna": _gpt(
        "gpt-5.6-luna", f"off {_ALL}", "high", instead="gpt-6-luna", **_PRO
    ),
    "gpt-5.5": _kept(
        "gpt-6.2-sol",
        "openai/gpt-5.5",
        272_000,
        128_000,
        "off low medium high xhigh",
        "high",
        window=1_050_000,
    ),
    "gemini-3.6-flash": _gemini(
        "gemini-3.6-flash",
        "minimal low medium high",
        "high",
        instead="gemini-3.8-flash",
    ),
    "nano-banana": _kept(
        "nano-banana-3", "google/gemini-nano-banana-2.1", 65_536, 32_768
    ),
    "nano-banana-pro": _kept(
        "nano-banana-3", "google/gemini-3-pro-image", 131_072, 32_768
    ),
    "gemma-4-31b": _kept(
        "", "google/gemma-4-31b-it", 262_144, 16_384, _UNSTATED, "high"
    ),
    "gemma-4-26b": _kept(
        "", "google/gemma-4-26b-a4b-it", 262_144, 65_536, _UNSTATED, "high"
    ),
    "qwen3.8-max": _kept(
        "qwen4-max",
        "qwen/qwen3.8-max-0902",
        1_000_000,
        131_072,
        "minimal low medium high xhigh",
        "xhigh",
    ),
    "qwen3.7-max": _kept(
        "qwen4-max", "qwen/qwen3.7-max", 1_000_000, 65_536, _UNSTATED, "high"
    ),
    "qwen3.7-plus": _kept(
        "qwen4-max", "qwen/qwen3.7-plus", 1_000_000, 65_536, _UNSTATED, "high"
    ),
    "qwen3-coder-next": _kept(
        "qwen4-max", "qwen/qwen3-coder-next", 262_144, 131_072, _UNSTATED, "high"
    ),
    "kimi-k2.7-code": _kept(
        "kimi-k3.1-pro",
        "moonshotai/kimi-k2.7-code",
        262_144,
        32_768,
        "low medium high",
        "high",
    ),
    "minimax-m3": _kept("minimax-m4", "minimax/minimax-m3", _1M, 65_536, ROUTER_SWITCH),
    "glm-5.3": _kept("glm-5.4", "z-ai/glm-5.3", _1M, 131_072, "low high max", "max"),
    "glm-5.2": _kept(
        "glm-5.4", "z-ai/glm-5.2", 1_000_000, 131_072, "off high xhigh", "high"
    ),
    "grok-4.6": _kept(
        "grok-4.7", "x-ai/grok-4.6", 500_000, 450_000, "low medium high xhigh", "high"
    ),
    "grok-4.5": _kept(
        "grok-4.7", "x-ai/grok-4.5", 500_000, 65_536, "low medium high", "high"
    ),
    "grok-4.3": _kept(
        "grok-4.7", "x-ai/grok-4.3", 1_000_000, 131_072, "off low medium high", "high"
    ),
    "mistral-large-4": _kept(
        "mistral-5-flash", "mistralai/mistral-large-4-0", _1M, 262_144, ROUTER_SWITCH
    ),
    "mistral-medium-3.5": _kept(
        "mistral-5-flash",
        "mistralai/mistral-medium-3-5",
        262_144,
        65_536,
        "none high",
        "high",
    ),
    "mistral-small-4": _kept(
        "mistral-5-nano",
        "mistralai/mistral-small-2603",
        262_144,
        65_536,
        "none high",
        "high",
    ),
    "ministral-3-14b": _kept(
        "mistral-5-nano", "mistralai/ministral-14b-2512", 262_144, 65_536
    ),
    "ministral-3-8b": _kept(
        "mistral-5-nano", "mistralai/ministral-8b-2512", 262_144, 65_536
    ),
    "muse-ember": _kept(
        "muse-ember-1.1", "meta/muse-ember", _1M, 131_072, f"minimal {_ALL}", "max"
    ),
    "hy4": _kept("", "tencent/hy4", _1M, 65_536, "off low high", "high"),
    "ripple-65b-preview": _kept(
        "", "ricursiveai/ripple-65b-preview", 131_072, 117_964, ROUTER_SWITCH
    ),
    "deepseek-v4.1-flash": _kept(
        "deepseek-v4.1-flash-1214",
        "deepseek/deepseek-v4.1-flash",
        _1M,
        131_072,
        "off low high max",
        "high",
    ),
}
KEPT |= {
    name: _claude(name, start, f"off {_ALL}", instead="claude-opus-5.6")
    for name, start in (
        ("claude-opus-5", "high"),
        ("claude-opus-4.8", "high"),
        ("claude-opus-4.7", "high"),
    )
}

# What OpenRouter lists for a model beside text, where that is more than pictures.
_TAKES = {
    "image audio video": (
        "google/gemini-3.5-flash-lite",
        "google/gemini-3.6-flash",
        "google/gemini-3.8-flash",
        "google/gemini-4-carbon",
        "google/gemini-4-hydrogen",
        "google/gemini-4-neon",
        "google/gemini-helium",
        "meta/muse-ember",
        "meta/muse-ember-1.1",
        "xiaomi/mimo-v2.6-flash",
        "xiaomi/mimo-v2.6-pro",
    ),
    "image video": (
        "google/gemma-4-26b-a4b-it",
        "google/gemma-4-31b-it",
        "minimax/minimax-m3",
        "minimax/minimax-m3.1-flash",
        "minimax/minimax-m4",
        "moonshotai/kimi-k3.1-pro",
        "qwen/qwen3.8-flash",
        "qwen/qwen3.8-max-0902",
        "qwen/qwen4-max",
        "z-ai/glm-5.3-flash",
        "z-ai/glm-5.4",
    ),
    "image audio": ("openai/gpt-6.3-astra",),
}

OPENROUTER: Shelf = {**OFFERED, **KEPT}
for _kinds, _models in _TAKES.items():
    for _body in OPENROUTER.values():
        if _body["model"] in _models:
            _body["takes"] = _kinds.split()

__all__ = ["OPENROUTER"]
