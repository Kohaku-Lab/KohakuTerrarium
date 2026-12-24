"""Whether a session file has vectors, for readers that do not search them."""

from collections.abc import Callable
from typing import Any

TABLE = "history_vectors"
ACTIVE_KEY = "active"


def space_row(key: str) -> str:
    """The row that describes the vectors of one embedding model."""
    return f"space:{key}"


def has_vectors(get: Callable[[str], Any]) -> bool:
    """Whether the model used last has vectors; ``get`` reads a row of the table."""
    active = get(ACTIVE_KEY)
    space = get(space_row(active)) if active else None
    return isinstance(space, dict) and bool(space.get("vectors"))


__all__ = ["ACTIVE_KEY", "TABLE", "has_vectors", "space_row"]
