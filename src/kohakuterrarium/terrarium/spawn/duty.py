"""What a creature owes the one that spawned it, and what that one knows of it."""

import math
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
    # Whether its creator had a word of it, or about it, since it last wrote to it.
    word: bool = False
    # A turn that ended without an answer while others may still write to it or work for
    # it: {content, source_event_type, turn_index}.
    held: dict[str, Any] | None = None
    # One of those others works on another machine.
    held_for_elsewhere: bool = False
    # Since when that machine cannot be asked, by the monotonic clock.
    unsure_since: float | None = None
    # ``held`` is of an earlier run of KT.
    recalled: bool = False
    # What became of the others since that run is not known yet.
    asleep: bool = False

    def kept(self) -> dict[str, Any]:
        waits = (
            {**self.held, "elsewhere": self.held_for_elsewhere} if self.held else None
        )
        return {
            "owes_answer": self.owes,
            "failure_told": self.failure_told,
            "answer_heard": self.heard,
            "waits_with": waits,
        }

    def recall(self, record: Mapping[str, Any]) -> None:
        """Take over what a run ``record`` holds."""
        self.owes = record.get("owes_answer")
        self.failure_told = bool(record.get("failure_told"))
        self.heard = bool(record.get("answer_heard"))
        if waits := record.get("waits_with"):
            self.held = {key: waits[key] for key in waits if key != "elsewhere"}
            self.held_for_elsewhere = bool(waits.get("elsewhere"))
            self.recalled = self.asleep = True

    def wake(self, by_itself: bool) -> None:
        """The others of its team are back too, or known to be away.

        Unless KT goes on ``by_itself``, one on a machine that is away is waited for as
        long as that takes.
        """
        self.asleep = False
        if self.held_for_elsewhere and not by_itself:
            self.unsure_since = math.inf


__all__ = ["Duty"]
