"""GPT-6 family presets for the Codex subscription provider."""

from typing import Any

from kohakuterrarium.llm.presets.groups import (
    CODEX_CONTEXT_WINDOW,
    _CODEX_SPEED_GROUP,
    _CODEX_ULTRAFAST_SPEED_GROUP,
    _GPT56_REASONING_GROUP,
    _GPT6_REASONING_GROUP,
)

PRESETS: dict[str, dict[str, Any]] = {
    "gpt-6-astra": {
        "provider": "codex",
        "model": "gpt-6-astra",
        "max_context": CODEX_CONTEXT_WINDOW,
        "max_output": 128000,
        "context_window": CODEX_CONTEXT_WINDOW,
        "reasoning_effort": "xhigh",
        "extra_body": {"websocket_mode": True},
        "variation_groups": {
            "reasoning": _GPT6_REASONING_GROUP,
            "speed": _CODEX_ULTRAFAST_SPEED_GROUP,
        },
    },
    "gpt-6.1-sol": {
        "provider": "codex",
        "model": "gpt-6.1-sol",
        "max_context": CODEX_CONTEXT_WINDOW,
        "max_output": 128000,
        "context_window": CODEX_CONTEXT_WINDOW,
        "reasoning_effort": "medium",
        "extra_body": {"websocket_mode": True},
        "variation_groups": {
            "reasoning": _GPT6_REASONING_GROUP,
            "speed": _CODEX_ULTRAFAST_SPEED_GROUP,
        },
    },
    "gpt-6-sol": {
        "provider": "codex",
        "model": "gpt-6-sol",
        "max_context": CODEX_CONTEXT_WINDOW,
        "max_output": 128000,
        "context_window": CODEX_CONTEXT_WINDOW,
        "reasoning_effort": "medium",
        "extra_body": {"websocket_mode": True},
        "variation_groups": {
            "reasoning": _GPT6_REASONING_GROUP,
            "speed": _CODEX_SPEED_GROUP,
        },
    },
    "gpt-6-luna": {
        "provider": "codex",
        "model": "gpt-6-luna",
        "background": True,
        "max_context": CODEX_CONTEXT_WINDOW,
        "max_output": 128000,
        "context_window": CODEX_CONTEXT_WINDOW,
        "reasoning_effort": "medium",
        "extra_body": {"websocket_mode": True},
        "variation_groups": {
            "reasoning": _GPT56_REASONING_GROUP,
            "speed": _CODEX_SPEED_GROUP,
        },
    },
}

# ``max_context`` is the model's total window (1M, input + output), not the
# Codex client's smaller operating budget; the reasoning default follows
# the same-family preset this one succeeds. Speed tiers follow models.dev
# ``experimental.modes``: 6.2-sol/6.2-astra carry ultrafast, terra does not.
PRESETS.update(
    {
        model: {
            "provider": "codex",
            "model": model,
            "max_context": CODEX_CONTEXT_WINDOW,
            "max_output": 128000,
            "context_window": CODEX_CONTEXT_WINDOW,
            "reasoning_effort": effort,
            "extra_body": {"websocket_mode": True},
            "variation_groups": {
                "reasoning": _GPT6_REASONING_GROUP,
                "speed": speed,
            },
        }
        for model, effort, speed in (
            ("gpt-6.2-sol", "medium", _CODEX_ULTRAFAST_SPEED_GROUP),
            ("gpt-6.2-astra", "xhigh", _CODEX_ULTRAFAST_SPEED_GROUP),
            ("gpt-6.1-terra", "xhigh", _CODEX_SPEED_GROUP),
        )
    }
)
