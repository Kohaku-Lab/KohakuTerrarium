"""The models of the providers that write down what is said, and how each is asked.

Read on 2026-12-26 from developers.openai.com, console.groq.com, docs.mistral.ai and
openrouter.ai.
"""

from dataclasses import dataclass

from kohakuterrarium.llm.pictures.models import (
    GOOGLE_HOST,
    OPENAI_HOST,
    OPENROUTER_HOST,
    XAI_HOSTS,
    host_of,
)
from kohakuterrarium.llm.profiles.types import LLMBackend

GROQ_HOST = "api.groq.com"
MISTRAL_HOST = "api.mistral.ai"

# Services with a chat endpoint like that of OpenAI that write nothing down there.
_WITHOUT = frozenset(
    {
        GOOGLE_HOST,
        *XAI_HOSTS,
        "api.deepseek.com",
        "api.xiaomimimo.com",
    }
)

NAMES = {
    "gpt-transcribe": "GPT Transcribe",
    "whisper-large-v3-turbo": "Whisper large v3 turbo",
    "whisper-large-v3": "Whisper large v3",
    "voxtral-mini-transcribe-3": "Voxtral Mini Transcribe 3",
    "voxtral-mini-transcribe-3-1": "Voxtral Mini Transcribe 3.1",
    "voxtral-small-transcribe-3": "Voxtral Small Transcribe 3",
}

_SHIPPED = {
    OPENAI_HOST: ("gpt-transcribe",),
    GROQ_HOST: ("whisper-large-v3-turbo", "whisper-large-v3"),
    MISTRAL_HOST: ("voxtral-mini-transcribe-3", "voxtral-small-transcribe-3"),
    OPENROUTER_HOST: (
        "openai/gpt-transcribe",
        "openai/whisper-large-v3-turbo",
        "mistralai/voxtral-mini-transcribe-3-1",
    ),
}
# US dollars for an hour of sound.
_PRICES = {
    (OPENAI_HOST, "gpt-transcribe"): 0.27,
    (GROQ_HOST, "whisper-large-v3-turbo"): 0.04,
    (GROQ_HOST, "whisper-large-v3"): 0.111,
}


@dataclass(frozen=True)
class Offered:
    """A service worth a key of its own though KT brings no chat models of it."""

    name: str
    title: str
    base_url: str
    key_env: str
    key_page: str


OFFERED = {
    one.name: one
    for one in (
        Offered(
            "groq",
            "Groq",
            f"https://{GROQ_HOST}/openai/v1",
            "GROQ_API_KEY",
            "https://console.groq.com/keys",
        ),
    )
}


def takes_sound(backend: LLMBackend) -> bool:
    """Whether a provider may have an endpoint for recordings."""
    kind = backend.backend_type or "openai"
    host = host_of(backend)
    return kind == "openai" and bool(host) and host not in _WITHOUT


def shipped_models(backend: LLMBackend) -> tuple[str, ...]:
    """The models KT knows at a provider, the first one first."""
    return _SHIPPED.get(host_of(backend), ()) if takes_sound(backend) else ()


def name_of(model: str) -> str:
    """What people call a model."""
    return NAMES.get(model.rpartition("/")[2], model)


def price_of(host: str, model: str) -> float | None:
    """What an hour of sound costs in US dollars, as far as the maker says it."""
    return _PRICES.get((host, model))


__all__ = [
    "GROQ_HOST",
    "MISTRAL_HOST",
    "OFFERED",
    "Offered",
    "name_of",
    "price_of",
    "shipped_models",
    "takes_sound",
]
