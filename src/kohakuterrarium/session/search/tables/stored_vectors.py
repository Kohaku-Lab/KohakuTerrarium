"""Whether a session file has vectors, for readers that do not search them."""

from collections.abc import Callable
from typing import Any

TABLE = "history_vectors"
# How far an index is built; a session of 2.2 names the size of its vectors there.
STATE_TABLE = "memory_state"
ACTIVE_KEY = "active"
# The embedding settings the vectors were made with last.
MODEL_KEY = "embedding"
# The seals of the KT that made them with these.
SEALS_KEY = "embedding_seals"


def space_row(key: str) -> str:
    """The row that describes the vectors of one embedding model."""
    return f"space:{key}"


def has_vectors(get: Callable[[str], Any]) -> bool:
    """Whether the model used last has vectors; ``get`` reads a row of the table."""
    active = get(ACTIVE_KEY)
    space = get(space_row(active)) if active else None
    return isinstance(space, dict) and bool(space.get("vectors"))


__all__ = [
    "ACTIVE_KEY",
    "MODEL_KEY",
    "SEALS_KEY",
    "STATE_TABLE",
    "TABLE",
    "has_vectors",
    "space_row",
]
