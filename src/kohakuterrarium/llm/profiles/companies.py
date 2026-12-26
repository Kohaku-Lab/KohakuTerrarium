"""Names and web pages of the companies setup knows, and what their keys look like."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderInfo:
    """How one provider is presented during setup."""

    id: str
    name: str
    key_page: str = ""
    billing_page: str = ""


_KNOWN = (
    ProviderInfo(
        "openai",
        "OpenAI",
        "https://platform.openai.com/api-keys",
        "https://platform.openai.com/settings/organization/billing",
    ),
    ProviderInfo(
        "anthropic",
        "Anthropic",
        "https://platform.claude.com/settings/keys",
        "https://platform.claude.com/settings/billing",
    ),
    ProviderInfo(
        "openrouter",
        "OpenRouter",
        "https://openrouter.ai/settings/keys",
        "https://openrouter.ai/settings/credits",
    ),
    ProviderInfo("gemini", "Google Gemini", "https://aistudio.google.com/apikey"),
    ProviderInfo(
        "deepseek",
        "DeepSeek",
        "https://platform.deepseek.com/api_keys",
        "https://platform.deepseek.com/top_up",
    ),
    ProviderInfo("qwen", "Qwen", "https://modelstudio.console.alibabacloud.com"),
    ProviderInfo("minimax", "MiniMax", "https://platform.minimax.io"),
    ProviderInfo("mimo", "Xiaomi MiMo", "https://platform.xiaomimimo.com"),
    ProviderInfo("kimi-code", "Kimi Code", "https://www.kimi.com/code/console"),
    ProviderInfo("glm-coding", "GLM Coding Plan", "https://open.bigmodel.cn"),
    ProviderInfo("opencode-go", "OpenCode Go", "https://opencode.ai"),
    # Without the page for its keys, setup offers it to nobody who looks for a model.
    ProviderInfo("groq", "Groq"),
    ProviderInfo("codex", "ChatGPT"),
    ProviderInfo("grok-subscription", "Grok"),
    ProviderInfo(
        "claude-code",
        "Claude Code",
        billing_page="https://claude.ai/settings/billing",
    ),
    ProviderInfo("agy", "Google Antigravity"),
    ProviderInfo("ollama", "Ollama"),
    ProviderInfo("lmstudio", "LM Studio"),
    ProviderInfo("rapid-mlx", "Rapid-MLX"),
    ProviderInfo("vllm", "vLLM"),
    ProviderInfo("llamacpp", "llama.cpp"),
    ProviderInfo("sglang", "SGLang"),
    ProviderInfo("mlx-lm", "MLX LM"),
    ProviderInfo("omlx", "oMLX"),
    ProviderInfo("koboldcpp", "KoboldCpp"),
    ProviderInfo("tabbyapi", "TabbyAPI"),
)

PROVIDERS: dict[str, ProviderInfo] = {info.id: info for info in _KNOWN}

# Providers a pasted key can belong to, in the order they are offered.
KEY_PROVIDERS: tuple[str, ...] = tuple(info.id for info in _KNOWN if info.key_page)

# Longer prefixes come first; ``sk-`` alone is used by several companies.
_PREFIXES: tuple[tuple[str, str], ...] = (
    ("sk-or-", "openrouter"),
    ("sk-ant-", "anthropic"),
    ("sk-proj-", "openai"),
    ("sk-svcacct-", "openai"),
    ("sk-admin-", "openai"),
    ("sk-kimi-", "kimi-code"),
    ("AIza", "gemini"),
)


def info(provider: str) -> ProviderInfo:
    """What setup shows for ``provider``; an unknown one is shown by its id."""
    return PROVIDERS.get(provider) or ProviderInfo(provider, provider)


def provider_of_key(key: str) -> str:
    """The provider a key belongs to by its first characters, or an empty string."""
    return next((name for start, name in _PREFIXES if key.startswith(start)), "")


__all__ = ["KEY_PROVIDERS", "PROVIDERS", "ProviderInfo", "info", "provider_of_key"]
