"""Models that a plan with a fixed price pays for: ChatGPT, Grok, Kimi Code, GLM."""

from typing import Any

from kohakuterrarium.llm.presets.groups import (
    CLAUDE_EFFORT,
    CODEX_CONTEXT_WINDOW,
    CODEX_EFFORTS,
    CODEX_SPEEDS,
    CODEX_SPEEDS_ULTRAFAST,
    GROK_EFFORTS,
    PLAIN_EFFORT,
    Group,
    levels,
)
from kohakuterrarium.llm.presets.shipped.build import Body, Shelf, shipped

_LOW_HIGH_MAX = {"reasoning": levels(CLAUDE_EFFORT, "low high max")}


def _codex(
    model: str, effort: str, speeds: Group = CODEX_SPEEDS_ULTRAFAST, **rest: Any
) -> Body:
    return shipped(
        model,
        CODEX_CONTEXT_WINDOW,
        128_000,
        body={"websocket_mode": True},
        groups={"reasoning": CODEX_EFFORTS, "speed": speeds},
        reasoning_effort=effort,
        **rest,
    )


CODEX: Shelf = {
    "gpt-6.2-sol": _codex("gpt-6.2-sol", "medium"),
    "gpt-6.3-astra": _codex(
        "gpt-6.3-astra", "medium", CODEX_SPEEDS, takes="image audio"
    ),
    "gpt-6.1-terra": _codex("gpt-6.1-terra", "xhigh", CODEX_SPEEDS),
    "gpt-6-luna": _codex("gpt-6-luna", "high", CODEX_SPEEDS, small=True),
    "gpt-6.2-astra": _codex("gpt-6.2-astra", "xhigh", instead="gpt-6.3-astra"),
    "gpt-6-astra": _codex("gpt-6-astra", "xhigh", instead="gpt-6.3-astra"),
    "gpt-6.1-sol": _codex("gpt-6.1-sol", "medium", instead="gpt-6.2-sol"),
    "gpt-6-sol": _codex("gpt-6-sol", "medium", CODEX_SPEEDS, instead="gpt-6.2-sol"),
    "gpt-daybreak-blue-latest": shipped(
        "gpt-daybreak-blue-latest",
        CODEX_CONTEXT_WINDOW,
        128_000,
        groups={"reasoning": CODEX_EFFORTS},
        reasoning_effort="medium",
        instead="",
    ),
}


def _grok(model: str, efforts: Group | None = GROK_EFFORTS, **rest: Any) -> Body:
    """Without a level in the request xAI thinks at its own, which is high."""
    groups = {"reasoning": efforts} if efforts else None
    return shipped(model, 500_000, 65_536, groups=groups, **rest)


GROK: Shelf = {
    "grok-4.7-subscription": _grok("grok-4.7"),
    "grok-4.7-build-fast-subscription": _grok("grok-4.7-build-fast", None),
    "grok-4.6-subscription": _grok("grok-4.6", instead="grok-4.7-subscription"),
    "grok-4.5-subscription": _grok(
        "grok-4.5",
        levels(PLAIN_EFFORT, "low medium high"),
        instead="grok-4.7-subscription",
    ),
}


def _kimi(model: str, effort: str = "", **rest: Any) -> Body:
    body = {"output_config": {"effort": effort}} if effort else None
    groups = _LOW_HIGH_MAX
    return shipped(model, 262_144, 32_768, body=body, groups=groups, **rest)


KIMI_CODE: Shelf = {
    "kimi-for-coding": _kimi("kimi-for-coding", window=1_048_576),
    "k3.2-flash": _kimi("k3.2-flash", "high", window=1_048_576),
    "k3.1-pro": _kimi("k3.1-pro", "high", window=1_048_576),
}


def _glm(model: str, context: int = 262_144, **rest: Any) -> Body:
    body = {"auth_as_bearer": True, "output_config": {"effort": "max"}}
    groups = _LOW_HIGH_MAX
    return shipped(
        model, context, 131_072, window=1_000_000, body=body, groups=groups, **rest
    )


GLM_CODING: Shelf = {
    "glm-5.4": _glm("glm-5.4"),
    "glm-5.3-flash": _glm("glm-5.3-flash", small=True),
    "glm-5.3": _glm("glm-5.3", instead="glm-5.4"),
    "glm-5.3-1m": _glm("glm-5.3", 1_000_000, instead="glm-5.4"),
    "glm-5.3-flash-1m": _glm("glm-5.3-flash", 1_000_000, instead="glm-5.3-flash"),
}

__all__ = ["CODEX", "GLM_CODING", "GROK", "KIMI_CODE"]
