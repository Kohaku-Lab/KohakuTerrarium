"""``GuestCreature``: the seat of an agent that runs outside KT and visits a graph.

It has no reasoning loop. What reaches it is handed to ``on_direct`` and wakes
whoever waits for it; what its agent says goes out as this creature's own text.
"""

import asyncio
import time
from collections.abc import Callable
from typing import Any

from kohakuterrarium.core.agent.turn.steps.running import TurnEnding
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.external.assembly import ExternalCreature
from kohakuterrarium.external.hearing import Hearing
from kohakuterrarium.external.types import ExternalInput
from kohakuterrarium.modules.output.event import OutputEvent

#: Event type of what the outside agent says through its seat.
GUEST_SAYS = "guest_says"
#: Event type of a question it puts to the user; ``context["question"]`` is its id.
GUEST_ASKS = "guest_asks"
#: ``context["to"]`` of a message addressed to the person in the session.
TO_USER = "user"
#: Of so many channel messages the line under them is kept until they are read.
NOTES_KEPT = 200
#: So much of what it did last is told.
LAST_LETTERS = 200


def guest_says(text: str, to: str = TO_USER) -> TriggerEvent:
    """One message of the outside agent, shown as a turn of its own."""
    return TriggerEvent(
        type=GUEST_SAYS, content=text, context={"to": to}, stackable=False
    )


class GuestCreature(ExternalCreature):
    """A creature whose agent sits outside KT and comes and goes like a user."""

    interfaces = frozenset({"converse", "tools", "triggers"})
    is_guest = True
    # What reads the record for the guest names them (``terrarium/guest/given.py``).
    tells_files = False

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.on_direct: Callable[[ExternalInput], None] | None = None
        # Set by the engine side of the seat (``terrarium/guest``).
        self.record: Any = None
        self.known_channels: set[str] = set()
        self.watcher: asyncio.Task | None = None
        self.left = False
        self._arrived = asyncio.Event()
        self.hearing = Hearing()
        # When the user wrote what the agent has not read yet.
        self._unread: list[float] = []
        self._to_ask: dict[str, OutputEvent] = {}
        # The line under a channel message by its id, such as who else reads it now.
        self._notes: dict[str, str] = {}
        self.last_seen = time.time()
        # What it did last: ``{at, what, to, text}``.
        self.last: dict[str, Any] | None = None
        super().__init__(*args, **kwargs)

    async def run_turn(self, inputs: list[ExternalInput]) -> None:
        for item in inputs:
            if item.kind == GUEST_SAYS:
                await self.host.emit_text(item.text)
            elif item.kind == GUEST_ASKS:
                question = self._to_ask.pop(item.metadata["question"])
                await self.output_router.emit(question)
            elif self.on_direct is not None:
                self.on_direct(item)
                if item.kind == "user_input" and not item.channel:
                    self._unread.append(time.time())
        self.announce()

    async def put_question(self, question: OutputEvent) -> None:
        """Show a question of the outside agent in a turn of its own."""
        self._to_ask[question.id] = question
        await self._process_event(
            TriggerEvent(
                type=GUEST_ASKS,
                content=question.payload["title"],
                context={"to": TO_USER, "question": question.id},
                stackable=False,
            )
        )

    async def _emit_output_wiring(
        self, trigger_event: TriggerEvent, ending: TurnEnding
    ) -> None:
        """Only what the guest tells everyone travels on its output wires."""
        context = trigger_event.context or {}
        if trigger_event.type == GUEST_SAYS and context.get("to") == TO_USER:
            await super()._emit_output_wiring(trigger_event, ending)

    def announce(self) -> None:
        """Wake every waiter: something new can be read."""
        self._arrived.set()
        self._arrived = asyncio.Event()

    @property
    def arrival(self) -> asyncio.Event:
        """Set at the next arrival; take it before reading what is there."""
        return self._arrived

    def seen(self) -> None:
        """Record contact from the outside agent."""
        self.last_seen = time.time()

    def was_here(self, at: float) -> None:
        """It was heard of last at the time ``at``, before this seat was made."""
        self.last_seen = at
        self.hearing = Hearing(since=at)

    def did(self, what: str, to: str, text: str) -> None:
        """Note what it did last, for lists of the agents outside KT."""
        text = " ".join(text.split())[:LAST_LETTERS]
        self.last = {"at": time.time(), "what": what, "to": to, "text": text}

    def note_under(self, message_id: str, note: str) -> None:
        """Keep what the reader of a channel message is told with it."""
        self._notes[message_id] = note
        for old in list(self._notes)[:-NOTES_KEPT]:
            del self._notes[old]

    def noted(self, message_id: str, *, keep: bool) -> str:
        """What :meth:`note_under` kept for a message, or ""."""
        if keep:
            return self._notes.get(message_id, "")
        return self._notes.pop(message_id, "")

    def has_read(self, until: float) -> None:
        """The agent was given every message up to the time ``until``."""
        self._unread = [at for at in self._unread if at > until]

    @property
    def idle_for(self) -> float:
        """Seconds without contact; 0 while the agent waits for messages."""
        return 0.0 if self.hearing.now else max(0.0, time.time() - self.last_seen)

    def presence(self) -> dict[str, Any]:
        """What is known about the outside agent: last contact, whether it hears a message
        now (:meth:`Hearing.facts`), since when it has not read words of the user
        (``unheard``), and what it did last here."""
        return {
            "last_seen": self.last_seen,
            **self.hearing.facts(),
            "unheard": self._unread[0] if self._unread else None,
            "last": self.last,
        }
