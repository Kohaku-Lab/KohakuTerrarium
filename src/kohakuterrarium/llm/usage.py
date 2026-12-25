"""The usage of requests that gave no answer to use.

A service charges for an answer that broke off, was stopped or came to nothing
as well. A provider keeps what such a request reported apart from the usage of
the answer it gave, until whoever asked has counted it.
"""

from collections.abc import Mapping
from typing import Any


def lost_usage(llm: Any) -> tuple[dict[str, Any], ...]:
    """What requests that gave no answer reported, as far as it is not counted."""
    kept = getattr(llm, "lost_usage", None)
    if not isinstance(kept, (tuple, list)):
        return ()
    return tuple(dict(usage) for usage in kept if usage and isinstance(usage, Mapping))


def take_lost_usage(llm: Any) -> tuple[dict[str, Any], ...]:
    """:func:`lost_usage`, given out once."""
    kept = lost_usage(llm)
    if kept:
        llm.lost_usage = ()
    return kept


__all__ = ["lost_usage", "take_lost_usage"]
