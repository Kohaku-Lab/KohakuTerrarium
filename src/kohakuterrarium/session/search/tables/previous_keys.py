"""The rows that the former index of a session file left in its ``state`` table."""

import re

REMOVED_KEY = "index:previous_removed"
STATE_KEY = re.compile(
    r"(.*):(?:cursor:(?:keywords|vectors:\d+)(?::(?:pending|revision))?"
    r"|indexed_(?:events|keywords|vectors:\d+)|generation)\Z",
    re.S,
)
DIMENSIONS_KEY = "vec_dimensions"


def is_previous_index_key(key: str) -> bool:
    """Whether a state key tells of the former index."""
    return key in (REMOVED_KEY, DIMENSIONS_KEY) or STATE_KEY.match(key) is not None


__all__ = ["DIMENSIONS_KEY", "REMOVED_KEY", "STATE_KEY", "is_previous_index_key"]
