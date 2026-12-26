"""Keys in the environment, found by the names of their variables."""

import os

from kohakuterrarium.llm.discovery.endpoints import SPEECH_ENDPOINTS
from kohakuterrarium.llm.profiles.api_keys import PROVIDER_KEY_MAP
from kohakuterrarium.llm.profiles.backends import load_backends
from kohakuterrarium.studio.setup.detect.source import Source


def key_variables() -> dict[str, str]:
    """The environment variable of every provider that takes a key."""
    named = {
        name: backend.api_key_env
        for name, backend in load_backends().items()
        if backend.api_key_env
    }
    return {**PROVIDER_KEY_MAP, **named}


def find_keys() -> list[Source]:
    """One source per variable that is set, but for services that KT knows for speech
    alone. No value is read."""
    present = set(os.environ)
    return [
        Source("env", provider, variable=variable)
        for provider, variable in key_variables().items()
        if variable in present and provider not in SPEECH_ENDPOINTS
    ]


__all__ = ["find_keys", "key_variables"]
