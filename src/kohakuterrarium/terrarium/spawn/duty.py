"""What a creature owes the one that spawned it, and what that one knows of it."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass
class Duty:
    """The answer to its first task; ``answer.py`` and ``cut_off.py`` change it.

    :meth:`kept` is what the run record of the session holds of it.
    """

    # Whether its creator still waits for the answer; None before a task of it.
    owes: bool | None = None
    # Its creator was told that its turns fail or that a restart cut its first task off,
    # and none has ended well since.
    failure_told: bool = False
    # Its creator heard it on a channel, and it did no work without a word since.
    heard: bool = False
    # Its creator heard it on a channel in the turn that runs.
    speaks: bool = False
    # A turn that ended without an answer while others may still write to it.
    held: dict[str, Any] | None = None
    # One of those others works on another machine.
    held_for_elsewhere: bool = False

    def kept(self) -> dict[str, bool | None]:
        return {
            "owes_answer": self.owes,
            "failure_told": self.failure_told,
            "answer_heard": self.heard,
        }

    def recall(self, record: Mapping[str, Any]) -> None:
        """Take over what a run ``record`` holds."""
        self.owes = record.get("owes_answer")
        self.failure_told = bool(record.get("failure_told"))
        self.heard = bool(record.get("answer_heard"))


__all__ = ["Duty"]
