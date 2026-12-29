"""Channel messages that a creature reads later, and when.

They wait in the event inbox without opening a turn. A turn that runs takes them at its
next boundary, and one that anything else opens takes them along. Otherwise a channel is
read once it has been quiet for a while or enough has come in, with a pause between two
such readings of one creature. A creature that somebody waits for and that has nothing
else to do reads at once, unless its last turn was opened by such a reading too.
"""

import asyncio
import math
import time
from collections.abc import Callable, Collection, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.events import LATER, WITH_NEXT, EventType, TriggerEvent
from kohakuterrarium.core.incoming.inbox import EventEnvelope, EventInbox
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class Pace:
    """When a creature reads what waits for it in a channel.

    ``quiet`` seconds after the last message or once ``messages`` wait, but ``pause``
    seconds after the reading before. ``quiet`` of ``inf`` waits for another turn.
    """

    quiet: float = 0.0
    messages: float = 1
    pause: float = 0.0

    @property
    def never(self) -> bool:
        return math.isinf(self.quiet)


AT_ONCE = Pace()
# Only another turn takes it.
WITH_ANOTHER = Pace(math.inf, math.inf)


def _channel(event: TriggerEvent) -> str:
    return str((event.context or {}).get("channel") or "")


def is_later(event: TriggerEvent) -> bool:
    return bool((event.context or {}).get(LATER))


def takes_later_along(env: EventEnvelope) -> bool:
    """Whether the turn that ``env`` keeps for itself reads what waits too: one of the
    user or of a Drive does, a rerun or a message sent before all others does not."""
    if env.alone or (env.event.context or {}).get("rerun"):
        return False
    kind = env.event.type
    return kind == EventType.USER_INPUT or kind.startswith("drive_")


class ReadsLater:
    """Holds one agent's messages for later and lets them open a turn when it is time.

    It also knows in which of the last turns the agent wrote in a channel.
    """

    def __init__(self, inbox: EventInbox, is_running: Callable[[], bool]) -> None:
        self._inbox = inbox
        self._is_running = is_running
        # Gives the pace of a channel now; whoever wires the channels sets it.
        self.pace_of: Callable[[str], Pace] = lambda _channel: AT_ONCE
        # Set for an agent that wakes at times of its own: whether it rests now.
        self.is_resting: Callable[[], bool] | None = None
        # Whether somebody waits for the agent now while it is in no turn.
        self.is_awaited: Callable[[], bool] = lambda: False
        self._read_at = -math.inf
        self._rests = False
        self._comes_again = False
        self._timer: asyncio.TimerHandle | None = None
        # Whether the next turn, and whether the last one, was opened to read what waited.
        self._opens_to_read = False
        self._opened_to_read = False
        self.turns = 0
        # Channel -> the number of the last turn in which the agent wrote there.
        self.wrote: dict[str, int] = {}
        # Called when ``turns`` or ``wrote`` changed.
        self.on_activity: Callable[[], None] | None = None

    # -- what waits ---------------------------------------------------------

    def hold(self, env: EventEnvelope) -> None:
        """Queue ``env`` without opening a turn for it."""
        self._rests = self._rests and self._comes_again
        env.aside = True
        self._inbox.put(env)

    def waiting(self) -> dict[str, list[EventEnvelope]]:
        """What waits by channel, oldest first, without what only another turn takes."""
        found: dict[str, list[EventEnvelope]] = {}
        for env in self._inbox.aside:
            if (env.event.context or {}).get(LATER) == WITH_NEXT:
                continue
            if is_later(env.event):
                found.setdefault(_channel(env.event), []).append(env)
        return found

    def unread_from(self, channel: str) -> set[str]:
        """The ids of those whose messages in ``channel`` the agent has still to read."""
        contexts = (env.event.context or {} for env in self._inbox.envelopes())
        return {
            context["sender_id"]
            for context in contexts
            if context.get("channel") == channel and context.get("sender_id")
        }

    @property
    def will_read(self) -> bool:
        """Whether something waits that will open a turn by itself."""
        return not self._rests and any(
            not self.pace_of(channel).never for channel in self.waiting()
        )

    def look(self) -> None:
        """Let what is due open a turn, and come back when the next is."""
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        waiting = self.waiting() if self._is_running() and not self._rests else {}
        due = {name: self._due_at(name, envs) for name, envs in waiting.items()}
        now = time.monotonic()
        ready = {name for name, at in due.items() if at <= now}
        soon = {name for name, at in due.items() if at < math.inf} - ready
        hurries = bool(soon) and not self._opened_to_read and self.is_awaited()
        if ready or hurries:
            if any(self.pace_of(name) != AT_ONCE for name in ready):
                self._read_at = now
            ready |= soon if hurries else set()
            self._opens_to_read = True
            logger.debug("Waiting channel messages are read", channels=sorted(ready))
            # Announces itself, which looks again.
            self.read_now(ready)
        elif (soonest := min(due.values(), default=math.inf)) < math.inf:
            self._timer = loop.call_later(soonest - now, self.look)

    def _due_at(self, channel: str, envs: list[EventEnvelope]) -> float:
        pace = self.pace_of(channel)
        at = envs[-1].queued_at + pace.quiet
        if len(envs) >= pace.messages:
            at = min(at, envs[int(pace.messages) - 1].queued_at)
        return max(at, self._read_at + pace.pause)

    def read_now(self, channels: Collection[str]) -> int:
        """Have what waits of ``channels`` open a turn; how many messages that is."""
        return self._inbox.bring_back(
            lambda event: event.type == EventType.CHANNEL_MESSAGE
            and _channel(event) in channels
        )

    def finish(self) -> float | None:
        """Read what waits now that nobody writes any more, without the quiet time.

        Seconds until that may be done, 0 when it was; None when nothing is to be read.
        """
        paces = {name: self.pace_of(name) for name in self.waiting()}
        paces = {name: pace for name, pace in paces.items() if not pace.never}
        if not paces:
            return None
        pause = max(pace.pause for pace in paces.values())
        left = self._read_at + pause - time.monotonic()
        if left > 0:
            return left
        self._read_at = time.monotonic()
        self.read_now(paces)
        return 0.0

    @contextmanager
    def rest(self) -> Iterator[None]:
        """What is held within it waited before: it opens no turn until something else
        has opened one or a new message comes."""
        self._rests = self._comes_again = True
        try:
            yield
        finally:
            self._comes_again = False

    def go_on(self) -> None:
        """Read what waits when it is time, after a :meth:`rest`."""
        self._rests = False
        self.look()

    def leave_to_next(self) -> None:
        """Have what waits stay until something else opens a turn."""
        for env in self._inbox.aside:
            (env.event.context or {}).pop(LATER, None)
        self.look()

    def renamed(self, old: str, new: str) -> None:
        """A channel is called otherwise from now on."""
        for env in self._inbox.envelopes():
            context = env.event.context or {}
            if LATER in context and context.get("channel") == old:
                context["channel"] = new
        if old in self.wrote:
            self.wrote[new] = self.wrote.pop(old)
            self._tell()
        self._inbox.on_change()

    # -- who is active --------------------------------------------------------

    def turn_began(self) -> None:
        self.turns += 1
        self._rests = False
        self._opened_to_read, self._opens_to_read = self._opens_to_read, False
        if self.wrote:
            self._tell()

    def wrote_in(self, channel: str) -> None:
        """The agent wrote in ``channel`` in the turn that runs."""
        if self.wrote.get(channel) != self.turns:
            self.wrote[channel] = self.turns
            self._tell()

    def is_active(self, channel: str, turns: float) -> bool:
        """Whether the agent wrote in ``channel`` within its last ``turns`` turns."""
        wrote = self.wrote.get(channel)
        return wrote is not None and self.turns - wrote < turns

    def _tell(self) -> None:
        if self.on_activity is not None:
            self.on_activity()

    def activity(self) -> dict[str, Any]:
        return {"turns": self.turns, "wrote": dict(self.wrote)}

    def recall(self, saved: Any) -> None:
        """Go on from the :meth:`activity` of an earlier process."""
        if isinstance(saved, dict):
            self.turns = int(saved.get("turns") or 0)
            self.wrote = {str(k): int(v) for k, v in (saved.get("wrote") or {}).items()}


__all__ = [
    "AT_ONCE",
    "LATER",
    "WITH_ANOTHER",
    "Pace",
    "ReadsLater",
    "is_later",
    "takes_later_along",
]
