"""Settings of the history search in a creature's config."""

from typing import Any


def history_embedding(config: Any) -> dict[str, Any] | None:
    """The embedding settings of ``history:``, or of ``memory:``, their former place."""
    for block in (getattr(config, "history", None), getattr(config, "memory", None)):
        if isinstance(block, dict) and isinstance(block.get("embedding"), dict):
            return block["embedding"]
    return None
