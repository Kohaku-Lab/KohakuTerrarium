"""The turn that runs, from its first event to the word that it is over."""

import asyncio
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.incoming.inbox import EventEnvelope, keeps_own_turn
from kohakuterrarium.core.recovery.broken_answer import BrokenAnswers
from kohakuterrarium.core.recovery.outage import Tries
from kohakuterrarium.core.spoken import SpokenText
from kohakuterrarium.utils.timing.work_clock import Scope


@dataclass(slots=True)
class TurnEnding:
    """How a turn ended.

    ``said`` is all its text, ``failure`` why it failed, and ``stopped`` that it was
    cut short, by whomever. Without ``publish_content`` its text is not handed on.
    """

    said: str = ""
    publish_content: bool = True
    failure: str = ""
    stopped: bool = False


@dataclass(eq=False)
class RunningTurn:
    """What one turn has taken in and said so far.

    ``run`` are its events: those it opened with, what joined, and behind them those
    of a turn that was stopped, which stand in the conversation already.
    """

    run: list[EventEnvelope]
    tries: Tries
    # Stops the time limits of those who wait for it while a person is asked.
    waits: Scope
    captures: list[Any] = field(default_factory=list)
    # How many of the events the model has finished answering.
    answered: int = 0
    # How often the model was asked.
    requests: int = 0
    said: SpokenText = field(default_factory=SpokenText)
    # The text of an answer that broke off, while the next one goes on from it.
    half_answer: list[str] = field(default_factory=list)
    fault: Exception | None = None
    broken_answers: BrokenAnswers = field(default_factory=BrokenAnswers)
    failure: str = ""
    publishes: bool = True
    # Whether the model was asked once more after an answer without a word.
    looked_again: bool = False
    # Somebody has cut it short.
    stopping: bool = False
    # How it ends, once that is known.
    how: str = ""
    # The outputs hear, or have heard, that it is over.
    told: bool = False
    # Something outside its rounds broke, which is told by ``failure``.
    broke: Exception | None = None
    over: "asyncio.Future[None]" = field(
        default_factory=lambda: asyncio.get_running_loop().create_future()
    )

    @property
    def primary(self) -> TriggerEvent:
        """The event that opened it."""
        return self.run[0].event

    @property
    def events(self) -> list[TriggerEvent]:
        return [env.event for env in self.run]

    @property
    def is_open(self) -> bool:
        """Whether others may join at all; none joins the startup turn."""
        return self.primary.type != EventType.STARTUP

    @property
    def is_shared(self) -> bool:
        """Whether others may join before the model is asked first."""
        return not (self.run[0].alone or keeps_own_turn(self.primary))

    @property
    def rerun_number(self) -> float:
        """The number of the rerun that opened it, or 0."""
        return self.run[0].number if self.run[0].goes_first else 0

    def ending(self) -> TurnEnding:
        return TurnEnding(self.said.text, self.publishes, self.failure, self.stopping)


__all__ = ["RunningTurn", "TurnEnding"]
