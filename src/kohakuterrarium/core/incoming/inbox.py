"""What waits for an agent, and who waits for each event."""

import asyncio
import itertools
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import karyo.creature.core as core

from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.incoming.pending import pending_id_of
from kohakuterrarium.llm.message import clean_content

if TYPE_CHECKING:
    from kohakuterrarium.core.loop.host import Loop


@dataclass
class TurnOutcome:
    """Describe how an awaited envelope participated in its consuming turn.

    ``stopped`` says why a plugin ended that turn, and is empty for any other end.
    """

    status: str = "ok"
    was_primary: bool = True
    interrupted_by_user: bool = False
    stopped: str = ""


@dataclass(eq=False)
class EventEnvelope:
    """An event with who waits for the turn that takes it, and who listens to that.

    ``number`` is its place among all others: the smaller one came first.
    """

    event: TriggerEvent
    future: "asyncio.Future | None" = None
    capture: Any = None
    # Nobody waits for it any more.
    withdrawn: bool = False
    # Opens the next turn by itself, before everything else that waits.
    alone: bool = False
    # Joins a turn without opening one.
    aside: bool = False
    # The user stopped its turn before that could begin.
    stopped: bool = False
    # A turn has put it into the conversation.
    told: bool = False
    # A turn has it already, although it stands in the queue still.
    taken: bool = False
    # The creature tells itself something; nobody is shown that it waits.
    internal: bool = False
    number: float = field(default_factory=itertools.count(1).__next__)
    queued_at: float = field(default_factory=time.monotonic)

    def __post_init__(self) -> None:
        self.event.content = clean_content(self.event.content)

    @property
    def sender(self) -> tuple[str, str]:
        return sender_key(self.event)

    @property
    def goes_first(self) -> bool:
        """Whether the last answer is made anew by it, before all that waits."""
        return bool((self.event.context or {}).get("rerun"))

    def resolve(
        self,
        status: str,
        *,
        was_primary: bool = False,
        interrupted_by_user: bool = False,
        stopped: str = "",
    ) -> None:
        """Tell whoever waits for the event how it ended; the first word counts."""
        if self.future is not None and not self.future.done():
            self.future.set_result(
                TurnOutcome(status, was_primary, interrupted_by_user, stopped)
            )


def keeps_own_turn(event: TriggerEvent) -> bool:
    """Whether the event opens a turn of its own instead of joining another."""
    return not event.stackable or bool((event.context or {}).get("await_turn"))


def sender_key(event: TriggerEvent) -> tuple[str, str]:
    """Identify who sent an event; events of one sender are taken in order."""
    ctx = event.context or {}
    if event.type == EventType.USER_INPUT:
        return ("user", "")
    if event.type.startswith("drive_"):
        return ("drive", str(ctx.get("drive_id") or ""))
    if event.job_id:
        return ("job", event.job_id)
    if sender := ctx.get("source") or ctx.get("sender"):
        return ("creature", str(sender))
    return (event.type, str(ctx.get("trigger_id") or ctx.get("trigger") or ""))


def _kind(event: TriggerEvent) -> str:
    """What the loop does with an event of this kind when nobody says otherwise."""
    if event.type == EventType.USER_INPUT:
        return "person"
    if event.type == EventType.STARTUP:
        return "startup"
    return "drive" if event.type.startswith("drive_") else "other"


class EventInbox:
    """What waits for the turns of one agent, in the queue of its :class:`Loop`."""

    def __init__(self) -> None:
        self._loop: "Loop | None" = None
        # Hears when what an event says or who sent it is another now.
        self.on_change: Callable[[], None] = lambda: None

    def use(self, loop: "Loop") -> None:
        """Wait in the queue of ``loop`` from now on."""
        self._loop = loop

    def __bool__(self) -> bool:
        """Whether something waits that opens a turn."""
        return len(self) > 0

    def __len__(self) -> int:
        return sum(not env.aside for env in self.envelopes())

    def envelopes(self) -> tuple[EventEnvelope, ...]:
        """Every queued envelope, oldest first."""
        waiting = self._loop.waiting if self._loop is not None else ()
        waiting = [env for env in waiting if not (env.taken or env.internal)]
        return tuple(sorted(waiting, key=lambda env: env.number))

    @property
    def aside(self) -> tuple[EventEnvelope, ...]:
        """What waits until something else opens a turn."""
        return tuple(env for env in self.envelopes() if env.aside)

    def put(self, env: EventEnvelope) -> None:
        """Queue ``env``, which opens a turn unless it is set aside."""
        event = env.event
        self._loop.step(
            core.Event(
                event,
                env.sender[1] or env.sender[0],
                tag=env,
                kind="other" if env.goes_first else _kind(event),
                own_turn=keeps_own_turn(event),
                wakes=not env.aside,
            )
        )

    def put_in_front(self, env: EventEnvelope) -> None:
        """Queue ``env`` as if it had come before all that waits."""
        first = min((one.number for one in self.envelopes()), default=env.number)
        env.number = min(env.number, first - 0.5)
        self.put(env)

    def set_aside(self, pred: Callable[[TriggerEvent], bool]) -> None:
        """Have the queued events matching ``pred`` open no turn, but join the next one.

        An event that keeps its own turn stays as it is.
        """
        found = [
            env
            for env in self.envelopes()
            if not env.aside and pred(env.event) and not keeps_own_turn(env.event)
        ]
        for env in found:
            env.aside = True
        self._loop.step(core.DontWakeFor(found))

    def bring_back(self, pred: Callable[[TriggerEvent], bool]) -> int:
        """Have what was set aside and matches ``pred`` open a turn; how many it is."""
        found = [env for env in self.aside if pred(env.event)]
        for env in found:
            env.aside = False
        if found:
            self._loop.step(core.WakeFor(found))
        return len(found)

    def has_event(self, pred: Callable[[TriggerEvent], bool]) -> bool:
        """Whether an event waits that opens a turn and matches ``pred``."""
        return any(not env.aside and pred(env.event) for env in self.envelopes())

    def find(self, pending_id: str) -> EventEnvelope | None:
        """The queued message with this id."""
        found = (e for e in self.envelopes() if pending_id_of(e.event) == pending_id)
        return next(found, None)

    def edit(self, pending_id: str, content: Any) -> bool:
        """Rewrite a queued event's content by its pending id."""
        env = self.find(pending_id)
        if env is not None:
            env.event.content = clean_content(content)
            self.on_change()
        return env is not None

    def remove_where(
        self, pred: Callable[[TriggerEvent], bool], status: str = "rejected"
    ) -> list[EventEnvelope]:
        """Drop the envelopes whose events match ``pred``, and tell who waits for them
        ``status``."""
        found = [env for env in self.envelopes() if pred(env.event)]
        self.drop(found, status)
        return found

    def drop(self, envelopes: Iterable[EventEnvelope], status: str) -> None:
        for env in envelopes:
            env.resolve(status)
            self._loop.step(core.DropEvent(env))

    def take_out(self, envelopes: Iterable[EventEnvelope]) -> None:
        """Queue these no longer: a turn has them, and tells who waits for them."""
        for env in envelopes:
            self._loop.step(core.DropEvent(env))

    def close(self) -> None:
        """Turn away what waits; what was set aside is read after the next start."""
        for env in self.aside:
            env.resolve("rejected")
        self.drop([env for env in self.envelopes() if not env.aside], "rejected")


__all__ = ["EventEnvelope", "EventInbox", "TurnOutcome", "keeps_own_turn", "sender_key"]
