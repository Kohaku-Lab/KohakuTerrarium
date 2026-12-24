"""Names KT shipped for models that are gone, by the model that takes their place."""

# provider -> model to run -> the names that mean it now.
_GONE: dict[str, dict[str, str]] = {
    "codex": {
        "gpt-6.2-sol": "gpt-5.6-sol gpt-5.5 gpt-5.4 gpt-5.3-codex gpt-5.1 gpt-4o",
        "gpt-6.1-terra": "gpt-5.6-terra",
        "gpt-6-luna": "gpt-5.6-luna gpt-5.4-mini gpt-5.3-codex-spark gpt-4o-mini",
    },
    "openai": {
        "gpt-6.2-sol": "gpt-5.3-codex gpt-5.1 gpt-4o",
        "gpt-6-luna": "gpt-4o-mini",
    },
    "anthropic": {
        "claude-opus-5.6": "claude-opus-4.6",
        "claude-sonnet-5.6": "claude-sonnet-4.6",
    },
    "gemini": {
        "gemini-4-carbon": "gemini-4-argon gemini-3.1-pro",
        "gemini-3.8-flash": "gemini-3.5-flash gemini-3-flash",
        "gemini-3.5-flash-lite": "gemini-3.1-flash-lite",
    },
    "grok-subscription": {
        "grok-4.7-subscription": (
            "grok-4.3-subscription grok-build-0.1-subscription"
            " grok-4.20-0309-reasoning-subscription"
            " grok-4.20-0309-non-reasoning-subscription"
            " grok-4.20-multi-agent-0309-subscription"
        ),
    },
    "glm-coding": {
        "glm-5.4": "glm-5.2 glm-5.2-1m glm-5.1 glm-4.7",
        "glm-5.3-flash": "glm-5-turbo glm-4.5-air",
    },
    "mimo": {
        "mimo-v2.6-pro": "mimo-v2.5-pro mimo-v2-pro",
        "mimo-v2.6-flash": "mimo-v2.5 mimo-v2-flash",
    },
    "openrouter": {
        "claude-opus-5.6": "claude-opus-4.6 claude-opus-4",
        "claude-sonnet-5.6": "claude-sonnet-4.6 claude-sonnet-4.5 claude-sonnet-4",
        "gpt-6.2-sol": "gpt-5.4 gpt-5.3-codex gpt-5.1 gpt-4o",
        "gpt-6-luna": "gpt-5.4-mini gpt-5.4-nano gpt-4o-mini",
        "gemini-4-carbon": "gemini-4-argon gemini-3.1-pro",
        "gemini-3.8-flash": "gemini-3.5-flash gemini-3-flash",
        "gemini-3.5-flash-lite": "gemini-3.1-flash-lite",
        "glm-5.4": "glm-5",
        "glm-5.3-flash": "glm-5-turbo",
        "grok-4.7": (
            "grok-4.20 grok-4.20-multi grok-4.1-fast grok-4-fast grok-4 grok-3"
            " grok-3-mini grok-code-fast"
        ),
        "kimi-k3.1-pro": "kimi-k2.6 kimi-k2.5 kimi-k2-thinking",
        "mimo-v2.6-pro": "mimo-v2.5-pro mimo-v2-pro",
        "mimo-v2.6-flash": "mimo-v2.5 mimo-v2-flash",
        "minimax-m4": "minimax-m2.7 minimax-m2.5",
        "mistral-5-flash": (
            "codestral devstral-2 devstral-medium magistral-medium mistral-large-3"
            " mistral-medium-3 mistral-medium-3.1 pixtral-large"
        ),
        "mistral-5-nano": "devstral-small magistral-small mistral-small-3.2",
        "qwen4-max": "qwen3.5-397b qwen3.5-plus qwen3-coder qwen3-coder-plus",
        "qwen3.8-flash": "qwen3.6-flash qwen3.5-flash qwen3.5-27b",
    },
}

RETIRED: dict[tuple[str, str], str] = {
    (provider, name): successor
    for provider, successors in _GONE.items()
    for successor, names in successors.items()
    for name in names.split()
}

__all__ = ["RETIRED"]
