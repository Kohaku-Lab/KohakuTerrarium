"""Waits for a model service that does not answer, and asks it again.

One :class:`OutageDesk` belongs to each creature. Its own turn and the sub-agents
it runs each hold :class:`Tries` of it, wait there after a passing fault, and are
woken there by the user.
"""

import asyncio
import random
import time
from collections.abc import Callable, Iterable
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from kohakuterrarium.core.events import EventNotice, EventType, TriggerEvent
from kohakuterrarium.llm.profiles.outage import outage_policy
from kohakuterrarium.llm.profiles.service_name import service_name
from kohakuterrarium.llm.profiles.types import model_identity_for
from kohakuterrarium.llm.recovery.outage import (
    LONGEST_WAIT_S,
    PassingFault,
    Turns,
    passing_fault,
)
from kohakuterrarium.session.history.inbound import SERVICE_BACK
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.clock import Clock
from kohakuterrarium.utils.timing.work_clock import WaitGroup, waiting_for_service

logger = get_logger(__name__)

GO_ON_TEXT = (
    "[The connection to your model broke off in the middle of your last turn. It "
    "answers again. Pick up where you left off and keep working on the task, "
    "without repeating what you already said or did.]"
)
# Added to a wait so that creatures which failed together do not return together.
_SPREAD = 0.1
_MOST_SPREAD_S = 15.0

_turns = Turns()
# Whether the creatures built here wait when no setting says so.
_unless_set: ContextVar[bool] = ContextVar("outage_unless_set", default=True)


class Woken(Enum):
    """What ended a wait."""

    TIME = "time"
    USER = "user"
    MODEL = "model"
    STOPPED = "stopped"


@dataclass
class _Wait:
    who: str
    service: str
    at: float
    attempt: int
    of: int
    changed: asyncio.Event = field(default_factory=asyncio.Event)
    woken: Woken = Woken.TIME


def go_on_event(
    trigger_id: str, text: str, detail: str, *, shown: str = ""
) -> TriggerEvent:
    """What the model reads to go on with a turn; clients show it as a notice.

    ``shown`` is what they show when it is not ``text``.
    """
    notice = {
        "trigger_id": trigger_id,
        "event_type": EventType.TIMER,
        "content": shown or text,
    }
    return TriggerEvent(
        type=EventType.TIMER,
        content=text,
        context={"trigger": trigger_id},
        prompt_override=text,
        notice=EventNotice("trigger_fired", detail, notice),
    )


def service_back_event() -> TriggerEvent:
    """Tells the model that an answer broke off and that it may go on."""
    return go_on_event(SERVICE_BACK, GO_ON_TEXT, "the service answers again")


async def take_next_key(llm: Any, exc: BaseException) -> bool:
    """Whether ``exc`` is about the key of ``llm``, and it now uses the next one."""
    take = getattr(llm, "take_next_key", None)
    return take is not None and await take(exc)


async def may_go_on(llm: Any, exc: BaseException) -> bool:
    """Whether waiting or another key may bring an answer after ``exc``."""
    if passing_fault(exc) is not None:
        return True
    keys = getattr(llm, "keys", None)
    if keys is None:
        return False
    return await asyncio.to_thread(keys.may_go_on, llm._api_key or "", exc)


async def _until_a_key_is_back(
    llm: Any, exc: BaseException, fault: PassingFault | None, now: float
) -> PassingFault | None:
    """``fault`` of ``exc``; when that is about the key of ``llm``, it is over once the
    first of several keys that rest may be asked again."""
    if (keys := getattr(llm, "keys", None)) is None:
        return fault
    back = await asyncio.to_thread(keys.returns_at, exc)
    if back is None:
        return fault
    # By the clock of the desk.
    back = now + max(0.0, back - time.time())
    if fault is not None and fault.until is not None and fault.until <= back:
        return fault
    return PassingFault(back)


class Tries:
    """The tries of one piece of work; an answer or the user starts them anew.

    ``waiting_off`` is set while a fault stands that would be waited out if a setting
    said so: the provider to set it for, "" when only the creature's config counts.
    """

    def __init__(self, desk: "OutageDesk", who: str = "") -> None:
        self._desk = desk
        self._who = who
        self._made = 0
        self._asked_at_once = False
        self._wait: _Wait | None = None
        self.waiting_off: str | None = None

    def answered(self) -> None:
        self._made = 0
        self._asked_at_once = False

    def returns_at(self, exc: BaseException) -> str | None:
        return self._desk.returns_at(exc)

    def wake(self) -> None:
        """Ask at once and count anew: the user has said something."""
        self._made = 0
        if self._wait is not None:
            self._desk.wake([self._wait], Woken.USER)

    async def again(
        self, exc: BaseException, llm: Any, *, at_once: bool = False
    ) -> Woken | None:
        """Wait until the service may be asked again after ``exc``.

        ``at_once``: the first try follows without a wait, unless the service named a time.
        Returns what ended the wait, or None when the fault stands: it does not
        pass, or only after hours, the setting is off, the tries are used up, or
        the user gave up. With another key of the provider the model is asked at once.
        """
        self.waiting_off = None
        if await take_next_key(llm, exc):
            return Woken.TIME
        desk = self._desk
        now = desk.clock.now()
        fault = await _until_a_key_is_back(llm, exc, passing_fault(exc, now), now)
        if fault is None or (fault.until or 0.0) - now > LONGEST_WAIT_S:
            return None
        if at_once and not self._asked_at_once and fault.until is None:
            self._asked_at_once = True
            return Woken.TIME
        provider = model_identity_for(llm).provider or ""
        policy = outage_policy(provider, desk.own, unless_set=desk.unless_set)
        attempt = self._made + 1
        if not policy.allows(attempt):
            if not policy.enabled:
                self.waiting_off = provider if desk.own is None else ""
            return None
        service = service_name(llm)
        wait_s = policy.wait_s(attempt)
        at = now + wait_s + random.uniform(0, min(wait_s * _SPREAD, _MOST_SPREAD_S))
        # A time told by the service counts; a shorter one only until it proved wrong.
        if fault.until is not None and (attempt == 1 or fault.until > at):
            at = fault.until
        at = _turns.take(provider or service, at, now)
        self._wait = _Wait(self._who, service, at, attempt, policy.tries)
        logger.info(
            "The model's service does not answer; waiting",
            service=service,
            attempt=attempt,
            seconds=round(at - now),
            error=str(exc),
        )
        try:
            woken = await desk.hold(self._wait)
        finally:
            self._wait = None
        self._made = 0 if woken in (Woken.USER, Woken.MODEL) else attempt
        return None if woken is Woken.STOPPED else woken


def wait_only_if_set(desks: "Iterable[OutageDesk]" = ()) -> None:
    """A script runs these creatures: a fault ends the turn unless a setting says to wait.

    Holds for ``desks`` and for every creature that is built in this context later.
    """
    _unless_set.set(False)
    for desk in desks:
        desk.unless_set = False


class OutageDesk:
    """Everything in one creature that waits for a service now.

    ``own`` is what the creature's config changes of the provider's setting;
    ``changed`` is called with :meth:`told` whenever that is another, and with it
    everybody in ``watchers``. ``waits`` is paused while anything waits here.
    ``unless_set`` is whether it waits when no setting says so.
    """

    def __init__(self, own: Any, changed: Callable[[dict[str, Any] | None], None]):
        self.own = own
        self.unless_set = _unless_set.get()
        self.clock = Clock()
        self.watchers: set[Callable[[], None]] = set()
        self.waits = WaitGroup()
        self._changed = changed
        self._waits: list[_Wait] = []
        self._waited = 0.0
        self._since = 0.0

    def tries(self, who: str = "") -> Tries:
        """The tries of the creature's own turn, or of the sub-agent ``who``."""
        return Tries(self, who)

    @property
    def waited_s(self) -> float:
        """How long something here has waited, all waits together."""
        running = self.clock.now() - self._since if self._waits else 0.0
        return self._waited + max(0.0, running)

    def told(self) -> dict[str, Any] | None:
        """The wait that ends first, for people; None while nothing waits."""
        if not self._waits:
            return None
        first = min(self._waits, key=lambda wait: wait.at)
        at = datetime.fromtimestamp(first.at, timezone.utc).isoformat()
        return {
            "service": first.service,
            "at": at,
            "try": first.attempt,
            "of": first.of,
            "who": first.who,
        }

    def try_now(self) -> bool:
        """Ask again at once; whether something waited."""
        return self.wake(self._waits, Woken.TIME)

    def stop_trying(self) -> bool:
        """Let every wait end with its fault; whether something waited."""
        return self.wake(self._waits, Woken.STOPPED)

    def user_spoke(self) -> None:
        """Ask at once and count anew."""
        self.wake(self._waits, Woken.USER)

    def model_changed(self) -> None:
        """Ask at once, and count anew: another service may answer."""
        self.wake(self._waits, Woken.MODEL)

    def returns_at(self, exc: BaseException | None) -> str | None:
        """When the service said that it answers again after ``exc``, if it did."""
        fault = passing_fault(exc, self.clock.now()) if exc is not None else None
        if fault is None or fault.until is None:
            return None
        return datetime.fromtimestamp(fault.until, timezone.utc).isoformat()

    @staticmethod
    def wake(waits: list[_Wait], woken: Woken) -> bool:
        for wait in waits:
            if not wait.changed.is_set():
                wait.woken = woken
                wait.changed.set()
        return bool(waits)

    async def hold(self, wait: _Wait) -> Woken:
        """Show ``wait`` and return when it is over."""
        if not self._waits:
            self._since = self.clock.now()
        self._waits.append(wait)
        self.waits.pause()
        self._tell()
        try:
            with waiting_for_service():
                # A clock that is set meanwhile does not change how long it takes.
                await self.clock.wait(wait.at - self.clock.now(), wait.changed)
            return wait.woken
        finally:
            waited = self.waited_s
            self._waits.remove(wait)
            self.waits.resume()
            if not self._waits:
                self._waited = waited
            self._tell()

    def _tell(self) -> None:
        self._changed(self.told())
        for watcher in list(self.watchers):
            watcher()


__all__ = [
    "GO_ON_TEXT",
    "OutageDesk",
    "Tries",
    "Woken",
    "go_on_event",
    "may_go_on",
    "service_back_event",
    "take_next_key",
]
