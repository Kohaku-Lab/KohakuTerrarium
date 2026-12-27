"""Names and web pages of the companies setup knows, and what their keys look like."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderInfo:
    """How one provider is presented during setup.

    ``addresses`` are where the OpenAI-compatible API of a company answers that KT
    brings no models of: one for each of its sites, each with keys of its own, which
    are made at ``key_page`` and ``other_key_pages``.
    """

    id: str
    name: str
    key_page: str = ""
    billing_page: str = ""
    addresses: tuple[str, ...] = ()
    other_key_pages: tuple[str, ...] = ()

    @property
    def key_pages(self) -> tuple[str, ...]:
        return (self.key_page, *self.other_key_pages) if self.key_page else ()


# In the order they are offered: the best known first.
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
    ProviderInfo("gemini", "Google Gemini", "https://aistudio.google.com/apikey"),
    ProviderInfo(
        "deepseek",
        "DeepSeek",
        "https://platform.deepseek.com/api_keys",
        "https://platform.deepseek.com/top_up",
    ),
    ProviderInfo(
        "openrouter",
        "OpenRouter",
        "https://openrouter.ai/settings/keys",
        "https://openrouter.ai/settings/credits",
    ),
    ProviderInfo("qwen", "Qwen", "https://modelstudio.console.alibabacloud.com"),
    ProviderInfo(
        "moonshot",
        "Kimi (Moonshot AI)",
        "https://platform.kimi.ai/console/api-keys",
        addresses=("https://api.moonshot.ai/v1", "https://api.moonshot.cn/v1"),
        other_key_pages=("https://platform.kimi.com/console/api-keys",),
    ),
    ProviderInfo(
        "zai",
        "Z.ai (Zhipu GLM)",
        "https://z.ai/manage-apikey/apikey-list",
        addresses=(
            "https://api.z.ai/api/paas/v4",
            "https://open.bigmodel.cn/api/paas/v4",
        ),
        other_key_pages=("https://bigmodel.cn/usercenter/proj-mgmt/apikeys",),
    ),
    ProviderInfo("minimax", "MiniMax", "https://platform.minimax.io"),
    ProviderInfo("mimo", "Xiaomi MiMo", "https://platform.xiaomimimo.com"),
    ProviderInfo(
        "xai",
        "xAI (Grok)",
        "https://console.x.ai/team/default/api-keys",
        addresses=("https://api.grok.com/v1",),
    ),
    ProviderInfo(
        "mistral",
        "Mistral AI",
        "https://console.mistral.ai/api-keys",
        addresses=("https://api.mistral.ai/v1",),
    ),
    ProviderInfo(
        "groq",
        "Groq",
        "https://console.groq.com/keys",
        addresses=("https://api.groq.com/openai/v1",),
    ),
    ProviderInfo(
        "siliconflow",
        "SiliconFlow",
        "https://cloud.siliconflow.com/account/ak",
        addresses=("https://api.siliconflow.com/v1", "https://api.siliconflow.cn/v1"),
        other_key_pages=("https://cloud.siliconflow.cn/account/ak",),
    ),
    ProviderInfo(
        "together",
        "Together AI",
        "https://api.together.ai/settings/projects/~current/api-keys",
        addresses=("https://api.together.ai/v1",),
    ),
    ProviderInfo(
        "fireworks",
        "Fireworks AI",
        "https://app.fireworks.ai/settings/users/api-keys",
        addresses=("https://api.fireworks.ai/inference/v1",),
    ),
    ProviderInfo(
        "cerebras",
        "Cerebras",
        "https://inference-docs.cerebras.ai/console/api-keys",
        addresses=("https://api.cerebras.ai/v1",),
    ),
    ProviderInfo(
        "deepinfra",
        "DeepInfra",
        "https://deepinfra.com/dash/keys",
        addresses=("https://api.deepinfra.com/v1/openai",),
    ),
    ProviderInfo(
        "huggingface",
        "Hugging Face",
        "https://huggingface.co/settings/tokens/new?ownUserPermissions=inference.serverless.write&tokenType=fineGrained",
        addresses=("https://router.huggingface.co/v1",),
    ),
    ProviderInfo("kimi-code", "Kimi Code", "https://www.kimi.com/code/console"),
    ProviderInfo("glm-coding", "GLM Coding Plan", "https://open.bigmodel.cn"),
    ProviderInfo("opencode-go", "OpenCode Go", "https://opencode.ai"),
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

# Providers a pasted key can belong to.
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
    ("xai-", "xai"),
    ("gsk_", "groq"),
    ("hf_", "huggingface"),
)


def info(provider: str) -> ProviderInfo:
    """What setup shows for ``provider``; an unknown one is shown by its id."""
    return PROVIDERS.get(provider) or ProviderInfo(provider, provider)


def title_at(provider: str, base_url: str) -> str:
    """The name of the company whose API ``provider`` has at ``base_url``, or ``""``."""
    known = PROVIDERS.get(provider)
    at = (base_url or "").rstrip("/")
    return known.name if known and at in known.addresses else ""


def provider_of_key(key: str) -> str:
    """The provider a key belongs to by its first characters, or an empty string."""
    return next((name for start, name in _PREFIXES if key.startswith(start)), "")


__all__ = [
    "KEY_PROVIDERS",
    "PROVIDERS",
    "ProviderInfo",
    "info",
    "provider_of_key",
    "title_at",
]
