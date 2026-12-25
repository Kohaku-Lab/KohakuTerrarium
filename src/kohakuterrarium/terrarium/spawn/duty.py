"""What a creature owes the one that spawned it."""

from dataclasses import dataclass
from typing import Any


@dataclass
class Duty:
    """The answer to its first task, and what its creator knows of its turns."""

    # Whether its creator still waits for the answer; None before a task of it.
    owes: bool | None = None
    # Its creator was told that its turns fail, and none has ended well since.
    failure_told: bool = False
    # Its creator heard it on a channel in the turn that runs.
    speaks: bool = False
    # Its creator heard it on a channel, and it did no work without a word since.
    heard: bool = False
    # A turn that ended without an answer while others may still write to it.
    held: dict[str, Any] | None = None


__all__ = ["Duty"]
