"""What people call the service behind a model."""

from typing import Any

from kohakuterrarium.llm.profiles.backend_registry import provider_title
from kohakuterrarium.llm.profiles.companies import PROVIDERS
from kohakuterrarium.llm.profiles.types import model_identity_for


def service_name(llm: Any) -> str:
    """The name for every sentence about the service of ``llm``: that of its provider,
    without a known one that of the model or of what runs it."""
    identity = model_identity_for(llm)
    provider = identity.provider or identity.provider_name
    if provider in PROVIDERS:
        return PROVIDERS[provider].name
    if provider:
        return provider_title(provider) or provider
    named = identity.model or getattr(llm, "creature_name", "")
    return named or type(llm).__name__


__all__ = ["service_name"]
