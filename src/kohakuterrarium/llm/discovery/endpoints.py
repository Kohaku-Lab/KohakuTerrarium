"""Inference endpoints with built-in model catalog support."""

import re

MIMO_ENDPOINT = "https://api.xiaomimimo.com/v1"

CATALOG_ENDPOINTS = {
    "deepseek": "https://api.deepseek.com",
    "qwen": "https://dashscope-us.aliyuncs.com/compatible-mode/v1",
    "opencode-go": "https://opencode.ai/inference/go/openai/v1",
    "minimax": "https://api.minimax.io/v1",
}

# Further sites of these companies, each with keys of its own and the same models.
OTHER_SITES = {
    "qwen": (
        "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
        "https://dashscope.aliyuncs.com/compatible-mode/v1",
    ),
    "minimax": ("https://api.minimaxi.com/v1",),
}

# These providers resolve environment keys through the configured backend record.
CATALOG_KEY_ENVS = {
    "deepseek": "DEEPSEEK_API_KEY",
    "qwen": "DASHSCOPE_API_KEY",
    "opencode-go": "OPENCODE_GO_API_KEY",
    "minimax": "MINIMAX_API_KEY",
}

# Services KT knows for speech alone; it brings no models for chats of them.
SPEECH_ENDPOINTS = {"groq": "https://api.groq.com/openai/v1"}
SPEECH_KEY_ENVS = {"groq": "GROQ_API_KEY"}

# A user may have a provider of their own by one of these names.
SHARED_NAMES = (*CATALOG_ENDPOINTS, *SPEECH_ENDPOINTS)

_QWEN_WORKSPACE = re.compile(
    r"https://[a-z0-9-]+\.(?:cn-beijing|ap-southeast-1|cn-hongkong|ap-northeast-1|eu-central-1)"
    r"\.maas\.aliyuncs\.com/compatible-mode/v1"
)


def catalog_kind(base_url: str) -> str:
    """Identify a catalog by the configured inference endpoint, including aliases."""
    if not isinstance(base_url, str):
        return ""
    url = base_url.rstrip("/")
    if url == MIMO_ENDPOINT:
        return "mimo"
    if url == CATALOG_ENDPOINTS["deepseek"] + "/v1":
        return "deepseek"
    if _QWEN_WORKSPACE.fullmatch(url):
        return "qwen"
    return next(
        (name for name, endpoint in CATALOG_ENDPOINTS.items() if endpoint == url), ""
    )


def is_site_of(name: str, base_url: str) -> bool:
    """Whether the provider ``name`` that KT brings lives at ``base_url``."""
    if catalog_kind(base_url) == name:
        return True
    return (base_url or "").rstrip("/") in OTHER_SITES.get(name, ())


def looks_like_bearer_endpoint(base_url: str) -> bool:
    lowered = (base_url or "").lower()
    return (
        "minimax" in lowered
        or "minimaxi" in lowered
        or lowered.rstrip("/") == "https://open.bigmodel.cn/api/anthropic"
    )
