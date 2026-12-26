"""Where a creature that another program runs stands in the conversation of that program."""

from collections.abc import Iterable
from typing import Any

HARNESS_STATE_SUFFIX = "external_harness"
# In a record that a copy of the session has from its original, which goes on with the
# conversation of the program itself.
COPIED = "copied"


def mark_copied(state: Any, keys: Iterable[str]) -> None:
    """Mark the records among ``keys`` of ``state``, the table of a new copy."""
    for key in keys:
        record = state.get(key) if key.endswith(f":{HARNESS_STATE_SUFFIX}") else None
        if isinstance(record, dict):
            state[key] = {**record, COPIED: True}


__all__ = ["COPIED", "HARNESS_STATE_SUFFIX", "mark_copied"]
