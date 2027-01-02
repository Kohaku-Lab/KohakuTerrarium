"""Option groups of the shipped models: thinking levels, speed, mode, cache.

An option is a patch of the preset. Each group exists once, so two models that
take a setting the same way cannot differ in how it is sent.
"""

from typing import Any

from kohakuterrarium.llm.profiles.efforts import (
    NOT_THINKING,
    REASONING_GROUPS,
    REASONING_ORDER,
)
from kohakuterrarium.llm.profiles.variations import apply_patch_map

Group = dict[str, dict[str, Any]]

# Where a thinking level goes in a request.
CODEX_EFFORT = "reasoning_effort"
OPENAI_EFFORT = "extra_body.reasoning.effort"
CLAUDE_EFFORT = "extra_body.output_config.effort"
PLAIN_EFFORT = "extra_body.reasoning_effort"
GEMINI_LEVEL = "extra_body.extra_body.google.thinking_config.thinking_level"

_SWITCH = "extra_body.reasoning.enabled"
_ALL = "low medium high xhigh max"

# The window of the GPT-6 line for a ChatGPT sign-in, input and output together.
CODEX_CONTEXT_WINDOW = 1_000_000


def levels(path: str, names: str) -> Group:
    """A group of the levels in ``names``, each written to ``path``."""
    return {name: {path: name} for name in names.split()}


def router_levels(names: str) -> Group:
    """The levels of a model behind OpenRouter; ``off`` and ``none`` stop thinking."""
    return {
        name: {_SWITCH: False} if name in NOT_THINKING else {OPENAI_EFFORT: name}
        for name in names.split()
    }


def gemini_levels(names: str) -> Group:
    """The levels of a Gemini model at Google's own endpoint."""
    return {name: {GEMINI_LEVEL: name.upper()} for name in names.split()}


def gemini_thinking(level: str) -> dict[str, Any]:
    """The ``extra_body`` of a Gemini preset that starts at ``level``."""
    patch = gemini_levels(level)[level]
    return apply_patch_map({}, patch)["extra_body"]


CODEX_EFFORTS = levels(CODEX_EFFORT, _ALL)
OPENAI_EFFORTS = levels(OPENAI_EFFORT, f"none {_ALL}")
ROUTER_EFFORTS = levels(OPENAI_EFFORT, _ALL)
CLAUDE_EFFORTS = levels(CLAUDE_EFFORT, _ALL)
GROK_EFFORTS = levels(PLAIN_EFFORT, "low medium high xhigh")
PLAIN_EFFORTS = levels(PLAIN_EFFORT, _ALL)
GEMINI_LEVELS = gemini_levels("minimal low medium high xhigh")

ROUTER_SWITCH: Group = {"off": {_SWITCH: False}, "on": {_SWITCH: True}}
MIMO_SWITCH: Group = {
    "off": {"extra_body.thinking.type": "disabled"},
    "on": {"extra_body.thinking.type": "enabled"},
}

# Service tiers of a ChatGPT sign-in; its fast mode is the tier "priority".
CODEX_SPEEDS: Group = {"normal": {}, "fast": {"service_tier": "priority"}}
CODEX_SPEEDS_ULTRAFAST: Group = {
    **CODEX_SPEEDS,
    "ultrafast": {"service_tier": "ultrafast"},
}
OPENAI_SPEEDS: Group = {"normal": {}, "fast": {"extra_body.service_tier": "priority"}}

# How a GPT model runs, apart from its effort; a ChatGPT sign-in refuses "pro".
GPT_MODES: Group = {"standard": {}, "pro": {"extra_body.reasoning.mode": "pro"}}

# How long Claude's cache keeps the beginning of a request.
CLAUDE_CACHE: Group = {
    "5m": {"extra_body.prompt_cache_ttl": "5m"},
    "1h": {"extra_body.prompt_cache_ttl": "1h"},
}

__all__ = [
    "CLAUDE_CACHE",
    "CLAUDE_EFFORT",
    "CLAUDE_EFFORTS",
    "CODEX_CONTEXT_WINDOW",
    "CODEX_EFFORTS",
    "CODEX_SPEEDS",
    "CODEX_SPEEDS_ULTRAFAST",
    "GEMINI_LEVELS",
    "GPT_MODES",
    "GROK_EFFORTS",
    "Group",
    "MIMO_SWITCH",
    "NOT_THINKING",
    "OPENAI_EFFORT",
    "OPENAI_EFFORTS",
    "OPENAI_SPEEDS",
    "PLAIN_EFFORT",
    "PLAIN_EFFORTS",
    "REASONING_GROUPS",
    "REASONING_ORDER",
    "ROUTER_EFFORTS",
    "ROUTER_SWITCH",
    "gemini_levels",
    "gemini_thinking",
    "levels",
    "router_levels",
]
