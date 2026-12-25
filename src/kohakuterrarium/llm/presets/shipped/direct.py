"""Models at the maker's own endpoint, paid by the token."""

from typing import Any

from kohakuterrarium.llm.presets.groups import (
    CLAUDE_CACHE,
    CLAUDE_EFFORTS,
    GPT_MODES,
    MIMO_SWITCH,
    OPENAI_EFFORT,
    OPENAI_SPEEDS,
    PLAIN_EFFORT,
    gemini_levels,
    gemini_thinking,
    levels,
)
from kohakuterrarium.llm.presets.shipped.build import Body, Shelf, shipped

_ALL = "low medium high xhigh max"
_FROM_NONE = f"none {_ALL}"
_TO_XHIGH = "none low medium high xhigh"
_GPT_WINDOW = 1_050_000


def _gpt(
    model: str,
    efforts: str,
    start: str,
    context: int = _GPT_WINDOW,
    *,
    window: int = _GPT_WINDOW,
    socket: bool = True,
    pro: bool = False,
    fast: bool = True,
    **rest: Any,
) -> Body:
    body: dict[str, Any] = {"reasoning": {"enabled": True, "effort": start}}
    if socket:
        body["websocket_mode"] = True
    groups = {"reasoning": levels(OPENAI_EFFORT, efforts)}
    if pro:
        groups["mode"] = GPT_MODES
    if fast:
        groups["speed"] = OPENAI_SPEEDS
    return shipped(
        model, context, 128_000, window=window, body=body, groups=groups, **rest
    )


OPENAI: Shelf = {
    "gpt-6.2-sol": _gpt("gpt-6.2-sol", _ALL, "medium", pro=True),
    "gpt-6.3-astra": _gpt("gpt-6.3-astra", _ALL, "medium", takes="image audio"),
    "gpt-6.1-terra": _gpt("gpt-6.1-terra", _FROM_NONE, "medium", pro=True),
    "gpt-6-luna": _gpt("gpt-6-luna", _FROM_NONE, "medium", pro=True, small=True),
    "gpt-5.6-sol": _gpt(
        "gpt-5.6-sol", _FROM_NONE, "high", pro=True, instead="gpt-6.2-sol"
    ),
    "gpt-5.6-terra": _gpt(
        "gpt-5.6-terra", _FROM_NONE, "high", pro=True, instead="gpt-6.1-terra"
    ),
    "gpt-5.6-luna": _gpt(
        "gpt-5.6-luna", _FROM_NONE, "high", pro=True, instead="gpt-6-luna"
    ),
    "gpt-5.5": _gpt("gpt-5.5", _TO_XHIGH, "high", 272_000, instead="gpt-6.2-sol"),
    "gpt-5.4": _gpt("gpt-5.4", _TO_XHIGH, "high", 400_000, instead="gpt-6.2-sol"),
}
OPENAI |= {
    model: _gpt(
        model,
        _TO_XHIGH,
        "high",
        400_000,
        window=400_000,
        socket=False,
        fast=False,
        instead="gpt-6-luna",
    )
    for model in ("gpt-5.4-mini", "gpt-5.4-nano")
}


def _claude(model: str, effort: str, **rest: Any) -> Body:
    body = {
        "thinking": {"type": "adaptive", "display": "summarized"},
        "output_config": {"effort": effort},
    }
    groups = {"reasoning": CLAUDE_EFFORTS, "cache": CLAUDE_CACHE}
    return shipped(model, 1_000_000, 128_000, body=body, groups=groups, **rest)


ANTHROPIC: Shelf = {
    "claude-sonnet-5.6": _claude("claude-sonnet-5-6", "medium"),
    "claude-opus-5.6": _claude("claude-opus-5-6", "medium"),
    "claude-fable-5.2": _claude("claude-fable-5-2", "high"),
    "claude-haiku-5.5": _claude("claude-haiku-5-5", "medium", small=True),
    "claude-fable-5.1": _claude("claude-fable-5-1", "high", instead="claude-fable-5.2"),
    "claude-fable-5": _claude("claude-fable-5", "high", instead="claude-fable-5.2"),
    "claude-opus-5.5": _claude("claude-opus-5-5", "medium", instead="claude-opus-5.6"),
    "claude-opus-5": _claude("claude-opus-5", "high", instead="claude-opus-5.6"),
    "claude-opus-4.8": _claude("claude-opus-4-8", "high", instead="claude-opus-5.6"),
    "claude-opus-4.7": _claude("claude-opus-4-7", "xhigh", instead="claude-opus-5.6"),
    "claude-sonnet-5.5": _claude(
        "claude-sonnet-5-5", "high", instead="claude-sonnet-5.6"
    ),
    "claude-sonnet-5": _claude("claude-sonnet-5", "high", instead="claude-sonnet-5.6"),
    # It takes a thinking budget and no effort.
    "claude-haiku-4.5": shipped(
        "claude-haiku-4-5",
        200_000,
        64_000,
        groups={"cache": CLAUDE_CACHE},
        instead="claude-haiku-5.5",
    ),
}


def _gemini(model: str, names: str, start: str, **rest: Any) -> Body:
    return shipped(
        model,
        1_048_576,
        65_536,
        body=gemini_thinking(start),
        groups={"thinking": gemini_levels(names)},
        takes="image audio video",
        **rest,
    )


GEMINI: Shelf = {
    "gemini-helium": _gemini("gemini-helium", "minimal low medium high xhigh", "high"),
    "gemini-4-neon": _gemini("gemini-4-neon", "low medium high xhigh", "high"),
    "gemini-4-carbon": _gemini("gemini-4-carbon", "low medium high", "medium"),
    "gemini-4-hydrogen": _gemini("gemini-4-hydrogen", "low medium high xhigh", "high"),
    "gemini-3.5-flash-lite": _gemini(
        "gemini-3.5-flash-lite", "minimal low medium high", "medium", small=True
    ),
    "gemini-3.8-flash": _gemini("gemini-3.8-flash", "low medium high", "high"),
    "gemini-3.6-flash": _gemini(
        "gemini-3.6-flash",
        "minimal low medium high",
        "high",
        instead="gemini-3.8-flash",
    ),
}

MIMO: Shelf = {
    "mimo-v2.6-pro": shipped(
        "mimo-v2.6-pro", 1_048_576, 131_072, groups={"thinking": MIMO_SWITCH}
    ),
    "mimo-v2.6-flash": shipped(
        "mimo-v2.6-flash",
        1_048_576,
        131_072,
        groups={"thinking": MIMO_SWITCH},
        small=True,
    ),
}


def _plain(
    model: str, context: int, output: int, names: str, start: str, **rest: Any
) -> Body:
    """A model that takes its effort as ``reasoning_effort``."""
    return shipped(
        model,
        context,
        output,
        body={"reasoning_effort": start},
        groups={"reasoning": levels(PLAIN_EFFORT, names)},
        **rest,
    )


DEEPSEEK: Shelf = {
    "deepseek-flash": _plain(
        "deepseek-flash", 1_000_000, 131_072, "low high max", "high", small=True
    ),
    "deepseek-v4-pro": _plain(
        "deepseek-v4-pro", 1_000_000, 131_072, "low high max", "high"
    ),
}

QWEN: Shelf = {
    "qwen4-max": _plain("qwen4-max", 1_000_000, 131_072, "low high xhigh", "high"),
    "qwen3.8-flash": shipped("qwen3.8-flash", 1_000_000, 131_072, small=True),
}

MINIMAX: Shelf = {
    "minimax-m4": _plain("MiniMax-M4", 1_000_000, 131_072, _ALL, "max"),
    "minimax-m3.1-flash": _plain(
        "MiniMax-M3.1-Flash", 1_000_000, 131_072, _ALL, "max", small=True
    ),
}

__all__ = [
    "ANTHROPIC",
    "DEEPSEEK",
    "GEMINI",
    "MIMO",
    "MINIMAX",
    "OPENAI",
    "QWEN",
]
