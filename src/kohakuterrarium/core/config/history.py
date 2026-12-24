"""Settings of the history search in a creature's config."""

from collections.abc import MutableMapping
from typing import Any


def history_embedding(config: Any) -> dict[str, Any] | None:
    """The embedding settings of ``history:``, or of ``memory:``, their former place."""
    for block in (getattr(config, "history", None), getattr(config, "memory", None)):
        if isinstance(block, dict) and isinstance(block.get("embedding"), dict):
            return block["embedding"]
    return None


def kept_embedding(config: Any) -> dict[str, Any] | None:
    """The embedding settings a session file keeps: without a key written there."""
    settings = history_embedding(config)
    if settings is None:
        return None
    return {name: value for name, value in settings.items() if name != "api_key"}


def move_former_embedding(data: Any) -> None:
    """Move ``memory: embedding:`` of one config file to ``history:``, in place.

    What ``history:`` already says wins, other keys of ``memory:`` stay, and a
    ``memory:`` block left empty goes.
    """
    memory = data.get("memory") if isinstance(data, MutableMapping) else None
    if not isinstance(memory, MutableMapping) or "embedding" not in memory:
        return
    place = list(data).index("memory") + 1
    former = memory.pop("embedding")
    history = data.get("history")
    if not isinstance(history, MutableMapping):
        if former is not None:
            _insert(data, place, "history", type(memory)(embedding=former))
    elif history.get("embedding") is None:
        history["embedding"] = former
    if not memory:
        del data["memory"]


def _insert(
    data: MutableMapping[str, Any], place: int, key: str, value: MutableMapping
) -> None:
    """Set ``key``; a YAML document keeps it at ``place``, before later comments."""
    data.pop(key, None)
    if hasattr(data, "insert"):
        data.insert(place, key, value)
    else:
        data[key] = value
