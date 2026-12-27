"""Names, sites and web pages of the companies setup knows, and what their keys look like."""

import json
import re
from dataclasses import dataclass
from importlib import resources

from kohakuterrarium.llm.discovery.endpoints import CATALOG_ENDPOINTS, OTHER_SITES

INTERNATIONAL, CHINA = "international", "china"
# What a company is called in some languages, and under ``also`` what else it is found by.
_OTHER_NAMES: dict[str, dict[str, str]] = json.loads(
    resources.files(__package__)
    .joinpath("company_names.json")
    .read_text(encoding="utf-8")
)
# A second provider of one company, at its other site.
_NUMBERED = re.compile(r"-\d+$")


@dataclass(frozen=True)
class Site:
    """One place where the API of a company answers, with keys of its own.

    ``where`` is ``INTERNATIONAL`` or ``CHINA`` for a company that has both; ``key_page``
    is where a key for it is made, if not where the others are.
    """

    base_url: str
    where: str = ""
    key_page: str = ""


@dataclass(frozen=True)
class ProviderInfo:
    """How one provider is presented during setup.

    ``sites`` are where the OpenAI-compatible API of a company answers: of each one that
    KT brings no models of, and of others that have more than one. A key is tried at
    these alone.
    """

    id: str
    name: str
    key_page: str = ""
    billing_page: str = ""
    sites: tuple[Site, ...] = ()

    @property
    def key_pages(self) -> tuple[tuple[str, str], ...]:
        """Each page where a key is made, with the site it is for."""
        if not self.key_page:
            return ()
        first = self.sites[0].where if self.sites else ""
        others = ((site.key_page, site.where) for site in self.sites if site.key_page)
        return ((self.key_page, first), *others)

    def name_in(self, lang: str) -> str:
        """What people who read ``lang`` call it."""
        return _OTHER_NAMES.get(self.id, {}).get(lang, self.name)


def _at(provider: str) -> tuple[Site, ...]:
    """The international sites of a provider KT brings."""
    others = OTHER_SITES[provider][:-1]
    return tuple(
        Site(url, INTERNATIONAL) for url in (CATALOG_ENDPOINTS[provider], *others)
    )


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
    ProviderInfo(
        "qwen",
        "Qwen",
        "https://modelstudio.console.alibabacloud.com",
        sites=(
            *_at("qwen"),
            Site(OTHER_SITES["qwen"][-1], CHINA, "https://bailian.console.aliyun.com"),
        ),
    ),
    ProviderInfo(
        "moonshot",
        "Kimi (Moonshot AI)",
        "https://platform.kimi.ai/console/api-keys",
        sites=(
            Site("https://api.moonshot.ai/v1", INTERNATIONAL),
            Site(
                "https://api.moonshot.cn/v1",
                CHINA,
                "https://platform.kimi.com/console/api-keys",
            ),
        ),
    ),
    ProviderInfo(
        "zai",
        "Z.ai (Zhipu GLM)",
        "https://z.ai/manage-apikey/apikey-list",
        sites=(
            Site("https://api.z.ai/api/paas/v4", INTERNATIONAL),
            Site(
                "https://open.bigmodel.cn/api/paas/v4",
                CHINA,
                "https://bigmodel.cn/usercenter/proj-mgmt/apikeys",
            ),
        ),
    ),
    ProviderInfo(
        "minimax",
        "MiniMax",
        "https://platform.minimax.io",
        sites=(
            *_at("minimax"),
            Site(OTHER_SITES["minimax"][-1], CHINA, "https://platform.minimaxi.com"),
        ),
    ),
    ProviderInfo("mimo", "Xiaomi MiMo", "https://platform.xiaomimimo.com"),
    ProviderInfo(
        "xai",
        "xAI (Grok)",
        "https://console.x.ai/team/default/api-keys",
        sites=(Site("https://api.grok.com/v1"),),
    ),
    ProviderInfo(
        "mistral",
        "Mistral AI",
        "https://console.mistral.ai/api-keys",
        sites=(Site("https://api.mistral.ai/v1"),),
    ),
    ProviderInfo(
        "groq",
        "Groq",
        "https://console.groq.com/keys",
        sites=(Site("https://api.groq.com/openai/v1"),),
    ),
    ProviderInfo(
        "siliconflow",
        "SiliconFlow",
        "https://cloud.siliconflow.com/account/ak",
        sites=(
            Site("https://api.siliconflow.com/v1", INTERNATIONAL),
            Site(
                "https://api.siliconflow.cn/v1",
                CHINA,
                "https://cloud.siliconflow.cn/account/ak",
            ),
        ),
    ),
    ProviderInfo(
        "together",
        "Together AI",
        "https://api.together.ai/settings/projects/~current/api-keys",
        sites=(Site("https://api.together.ai/v1"),),
    ),
    ProviderInfo(
        "fireworks",
        "Fireworks AI",
        "https://app.fireworks.ai/settings/users/api-keys",
        sites=(Site("https://api.fireworks.ai/inference/v1"),),
    ),
    ProviderInfo(
        "cerebras",
        "Cerebras",
        "https://inference-docs.cerebras.ai/console/api-keys",
        sites=(Site("https://api.cerebras.ai/v1"),),
    ),
    ProviderInfo(
        "deepinfra",
        "DeepInfra",
        "https://deepinfra.com/dash/keys",
        sites=(Site("https://api.deepinfra.com/v1/openai"),),
    ),
    ProviderInfo(
        "huggingface",
        "Hugging Face",
        "https://huggingface.co/settings/tokens/new?ownUserPermissions=inference.serverless.write&tokenType=fineGrained",
        sites=(Site("https://router.huggingface.co/v1"),),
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
_BY_NAME = {info.name: info for info in _KNOWN}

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


def _here(provider: str, base_url: str) -> tuple[ProviderInfo, Site] | None:
    """The company whose API ``provider`` has at ``base_url``, and which site it is."""
    known = PROVIDERS.get(_NUMBERED.sub("", provider))
    at = (base_url or "").rstrip("/")
    sites = known.sites if known else ()
    return next(((known, site) for site in sites if site.base_url == at), None)


def title_at(provider: str, base_url: str) -> str:
    """The name of the company whose API ``provider`` has at ``base_url``, or ``""``."""
    here = _here(provider, base_url)
    return here[0].name if here else ""


def site_at(provider: str, base_url: str) -> str:
    """Which of the two sites of its company ``provider`` uses at ``base_url``."""
    here = _here(provider, base_url)
    return here[1].where if here else ""


def name_in(name: str, lang: str) -> str:
    """The company that is called ``name`` in English, as it is called in ``lang``."""
    return _BY_NAME[name].name_in(lang) if name in _BY_NAME else name


def provider_of_key(key: str) -> str:
    """The provider a key belongs to by its first characters, or an empty string."""
    return next((name for start, name in _PREFIXES if key.startswith(start)), "")


__all__ = [
    "CHINA",
    "INTERNATIONAL",
    "KEY_PROVIDERS",
    "PROVIDERS",
    "ProviderInfo",
    "Site",
    "info",
    "name_in",
    "provider_of_key",
    "site_at",
    "title_at",
]
