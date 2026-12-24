"""Reading what a Responses endpoint sends."""

from typing import Any


def event_field(value: Any, name: str) -> Any:
    """Read a wire field from SDK objects or JSON dictionaries."""
    return value.get(name) if isinstance(value, dict) else getattr(value, name, None)
