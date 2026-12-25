"""What in the model settings and limits of a creature cannot be read."""

from collections.abc import Iterator
from typing import Any

from kohakuterrarium.utils.wording.config_values import (
    A_MAPPING,
    A_NUMBER,
    A_TEXT,
    is_number,
    wrong_kind,
)

# The keys that are read in `controller:` and beside it, each with an example.
_NUMBERS = {"temperature": "0.7", "max_tokens": "4096"}
_MAPPINGS = {
    "extra_body": "{top_p: 0.9}",
    "retry_policy": "{max_retries: 3}",
}
_TEXTS = {
    "llm": "my-model",
    "llm_profile": "my-model",
    "model": "my-model",
    "provider": "my-provider",
    "base_url": "https://example.com/v1",
    "api_key_env": "MY_API_KEY",
}
MODEL_KEYS = (*_NUMBERS, *_MAPPINGS, *_TEXTS)

_COMPACT_LIMITS = {
    "max_tokens": 100000,
    "at_most": 100000,
    "threshold": 0.8,
    "target": 0.5,
    "keep_recent_turns": 8,
    "cooldown_seconds": 30,
    "when_idle": 100000,
}
# The limits that 0 turns off.
_MAY_BE_NONE = frozenset({"at_most", "when_idle"})


def model_mistakes(place: str, value: Any) -> Iterator[str]:
    """What is wrong with ``value`` at ``place``, whose last part is a model key."""
    key = place.rpartition(".")[2]
    if key in _NUMBERS:
        if not is_number(value):
            yield wrong_kind(place, value, A_NUMBER, f"{key}: {_NUMBERS[key]}")
    elif value and key in _MAPPINGS:
        if not isinstance(value, dict):
            yield wrong_kind(place, value, A_MAPPING, f"{key}: {_MAPPINGS[key]}")
    elif value and not isinstance(value, str):
        yield wrong_kind(place, value, A_TEXT, f"{key}: {_TEXTS[key]}")


def compact_mistakes(key: str, stated: Any) -> Iterator[str]:
    """What is wrong with a ``compact:`` block; its limits count unless it is off."""
    if not stated:
        return
    if not isinstance(stated, dict):
        yield wrong_kind(key, stated, A_MAPPING, "compact: {threshold: 0.8}")
        return
    if (enabled := stated.get("enabled")) is not None and not enabled:
        return
    for name, example in _COMPACT_LIMITS.items():
        value = stated.get(name)
        if value is None or is_number(value) or (name in _MAY_BE_NONE and not value):
            continue
        yield wrong_kind(f"{key}.{name}", value, A_NUMBER, f"{name}: {example}")
