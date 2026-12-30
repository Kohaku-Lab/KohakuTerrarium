"""The picture models KT knows, by who serves them, and what each one can do.

Read on 2026-12-26 from ai.google.dev, developers.openai.com, docs.x.ai and
``openrouter.ai/api/v1/images/models``.
"""

from dataclasses import dataclass, replace
from urllib.parse import urlsplit

from kohakuterrarium.llm.presets.prices import bare_model
from kohakuterrarium.llm.profiles.types import LLMBackend

# How a service is asked for a picture.
CODEX, GROK, IMAGES, GEMINI = "codex", "grok", "openai", "gemini"

GOOGLE_HOST = "generativelanguage.googleapis.com"
OPENAI_HOST = "api.openai.com"
OPENROUTER_HOST = "openrouter.ai"
XAI_HOSTS = frozenset({"api.x.ai", "api.grok.com"})

SIZES = ("1K", "2K", "4K", "8K")


@dataclass(frozen=True)
class Abilities:
    """What a model can be asked for beside the words.

    An empty tuple means that the service has no such field.
    """

    references: int = 16
    ratios: tuple[str, ...] = ()
    sizes: tuple[str, ...] = ()
    qualities: tuple[str, ...] = ()
    transparent: bool = False
    # The most pictures of one request.
    many: int = 1
    gif: bool = False


_COMMON = ("1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9")
_GPT = Abilities(
    ratios=(*_COMMON, "1:2", "2:1", "1:3", "3:1"),
    sizes=SIZES[:3],
    qualities=("low", "medium", "high"),
    transparent=True,
    many=10,
    gif=True,
)
_BANANA = Abilities(
    references=14, ratios=(*_COMMON, "1:4", "4:1", "1:8", "8:1"), sizes=SIZES[:3]
)
_GROK = Abilities(
    references=5,
    ratios=(
        *("1:1", "2:3", "3:2", "3:4", "4:3", "9:16", "16:9", "1:2", "2:1"),
        *("9:19.5", "19.5:9", "9:20", "20:9", "21:9", "5:2"),
    ),
    sizes=SIZES[:2],
    many=10,
)

_ABILITIES: dict[str, Abilities] = {
    "gpt-image-2": replace(_GPT, transparent=False),
    "gpt-image-2.5-flare": _GPT,
    "gpt-image-2.5-sunburst": _GPT,
    "gpt-image-2.6-flare": _GPT,
    "gpt-image-2.6-sunburst": _GPT,
    "gemini-nano-banana-3": replace(_BANANA, sizes=SIZES, transparent=True),
    "gemini-nano-banana-2.1": _BANANA,
    "gemini-3.1-flash-image": _BANANA,
    "gemini-3.1-flash-lite-image": replace(_BANANA, sizes=SIZES[:1]),
    "gemini-3-pro-image": replace(_BANANA, ratios=_COMMON),
    "gemini-2.5-flash-image": Abilities(references=3, ratios=_COMMON),
    "grok-imagine-image-2.0": replace(_GROK, qualities=("low", "medium")),
    "grok-imagine-image": _GROK,
}
# The ChatGPT sign-in takes the words and the pictures and chooses the rest itself.
_BY_SIGN_IN = Abilities(references=5, transparent=True, gif=True)
# A model KT does not know: what an images endpoint takes at the least.
_UNKNOWN = {
    IMAGES: Abilities(transparent=True),
    GEMINI: Abilities(references=14),
    GROK: _GROK,
}

NAMES: dict[str, str] = {
    "gpt-image-2": "GPT Image 2",
    "gpt-image-2.5-flare": "GPT Image 2.5 Flare",
    "gpt-image-2.5-sunburst": "GPT Image 2.5 Sunburst",
    "gpt-image-2.6-flare": "GPT Image 2.6 Flare",
    "gpt-image-2.6-sunburst": "GPT Image 2.6 Sunburst",
    "gemini-nano-banana-3": "Nano Banana 3",
    "gemini-nano-banana-2.1": "Nano Banana 2.1",
    "gemini-3.1-flash-image": "Nano Banana 2",
    "gemini-3.1-flash-lite-image": "Nano Banana 2 Lite",
    "gemini-3-pro-image": "Nano Banana Pro",
    "gemini-2.5-flash-image": "Nano Banana",
    "grok-imagine-image-2.0": "Grok Imagine Image 2.0",
    "grok-imagine-image": "Grok Imagine Image",
}

_GPTS = (
    "gpt-image-2.6-sunburst",
    "gpt-image-2.6-flare",
    "gpt-image-2.5-sunburst",
    "gpt-image-2.5-flare",
)
_BANANAS = (
    "gemini-nano-banana-3",
    "gemini-nano-banana-2.1",
    "gemini-3.1-flash-image",
    "gemini-3.1-flash-lite-image",
    "gemini-3-pro-image",
)
_GROKS = ("grok-imagine-image-2.0", "grok-imagine-image")


def host_of(backend: LLMBackend) -> str:
    """The host a provider is reached at, ``""`` for one with a sign-in."""
    try:
        return (urlsplit(backend.base_url or "").hostname or "").lower()
    except ValueError:
        return ""


def format_of(backend: LLMBackend) -> str:
    """How pictures are asked of a provider; empty for one that has none."""
    match backend.backend_type or "openai":
        case "codex" | "codex-oauth":
            return CODEX
        case "grok-subscription":
            return GROK
        case "openai":
            return GEMINI if host_of(backend) == GOOGLE_HOST else IMAGES
        case _:
            return ""


def own_formats(backend: LLMBackend) -> tuple[str, ...]:
    """How a model that a user adds to a provider can be asked; empty where none can be
    added, as at a sign-in."""
    match format_of(backend):
        case "openai" | "gemini":
            return (IMAGES, GEMINI)
        case "codex" if backend.base_url:
            return (CODEX, IMAGES, GEMINI)
    return ()


def shipped_models(backend: LLMBackend) -> tuple[str, ...]:
    """The ids of the picture models KT knows at a provider, the first one first."""
    match format_of(backend), host_of(backend):
        case ("codex", _):
            return _GPTS
        case ("grok", _):
            return _GROKS
        case ("gemini", _):
            return _BANANAS
        case ("openai", host) if host == OPENAI_HOST:
            return _GPTS
        case ("openai", host) if host == OPENROUTER_HOST:
            ours = (*(f"google/{one}" for one in _BANANAS),)
            ours += tuple(f"openai/{one}" for one in _GPTS)
            return (*ours, f"x-ai/{_GROKS[0]}")
        case ("openai", host) if host in XAI_HOSTS:
            return _GROKS
    return ()


def abilities_of(model: str, form: str, host: str = "") -> Abilities:
    """What ``model`` can be asked for in the format ``form``."""
    if form == CODEX:
        return _BY_SIGN_IN
    known = _ABILITIES.get(bare_model(model))
    if known is None:
        return _UNKNOWN[form]
    if known.gif and host == OPENROUTER_HOST:
        return replace(known, sizes=(), gif=False)
    return known


def name_of(model: str) -> str:
    """What people call a model; the id itself for one KT does not know."""
    return NAMES.get(bare_model(model), model)


__all__ = [
    "Abilities",
    "CODEX",
    "GEMINI",
    "GOOGLE_HOST",
    "GROK",
    "IMAGES",
    "OPENROUTER_HOST",
    "SIZES",
    "XAI_HOSTS",
    "abilities_of",
    "format_of",
    "host_of",
    "name_of",
    "own_formats",
    "shipped_models",
]
