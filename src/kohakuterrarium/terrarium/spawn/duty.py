"""What the creator of a creature heard of it on channels."""

from dataclasses import dataclass
from typing import Any


@dataclass
class Duty:
    """Beside ``owes_answer`` and ``failure_told`` of the creature, see ``answer.py``."""

    # In the turn that runs.
    speaks: bool = False
    # At all, and it did no work without a word since.
    heard: bool = False
    # A turn that ended without an answer while others may still write to it.
    held: dict[str, Any] | None = None


__all__ = ["Duty"]
