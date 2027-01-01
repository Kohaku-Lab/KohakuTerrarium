"""What the model is told about how the user's messages reached it.

Several messages read together are numbered, one that joins running work says
so, and "Send now" names the requests it cut off. The texts are slips: only the
model reads them, each beside the message it belongs to.
"""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.core.agent.turn.inbound import is_inbound
from kohakuterrarium.core.controller.context import format_events_for_context
from kohakuterrarium.core.conversation.locator import (
    is_answerable_message,
    turn_opening_index,
)
from kohakuterrarium.core.conversation.mend import is_empty_content
from kohakuterrarium.core.conversation.slips import (
    CUT_OFF_HEAD,
    CUT_OFF_TAIL,
    SEPARATE_SLIP,
    WORKING_SLIP,
    placed_slips,
)
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.incoming.listening import note_listening
from kohakuterrarium.core.incoming.viewing import note_viewing
from kohakuterrarium.core.incoming.readers import note_readers
from kohakuterrarium.core.incoming.ways import note_ways
from kohakuterrarium.core.slips.model import Pair, Slip
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.utils.wording.answered import split_answered

REQUESTS_SOURCE = "user_messages"
# Events that get a record of their own and appear as a message of the user.
INPUT_TYPES = ("user_input", "trigger")
_QUOTE_CHARS = 200
# Where the event of an answer made anew has the requests it is about.
QUOTES = "quotes"


def quote_request(content: Any) -> str:
    """The beginning of a request on one line."""
    _, said = split_answered(content)
    text = " ".join(render_content_text(said).split())
    return text if len(text) <= _QUOTE_CHARS else text[: _QUOTE_CHARS - 1] + "…"


def cut_off_slip(requests: list[str]) -> str:
    """What to tell about unfinished ``requests``; they may be unknown."""
    if not requests:
        return f"{CUT_OFF_HEAD}. {CUT_OFF_TAIL}"
    listed = "\n".join(f'- "{request}"' for request in requests)
    return f"{CUT_OFF_HEAD}:\n{listed}\n{CUT_OFF_TAIL}"


def attach_request_slips(
    events: list[TriggerEvent],
    recorded: list[TriggerEvent],
    *,
    working: bool = False,
    cut_off: list[str] | None = None,
) -> list[Slip]:
    """Give each message of the user among ``events`` its slip; return them.

    ``recorded`` are the events with a user record, in the order of the records.
    ``cut_off`` are the requests that "Send now" left unfinished, None without that.
    """
    for event in events:
        event.slip = None
    written = [
        event
        for event in events
        if event.type == "user_input" and not is_empty_content(event.content)
    ]
    separate = len(written) > 1
    lines = [cut_off_slip(cut_off)] if cut_off is not None else []
    lines += [WORKING_SLIP] if working else []
    lines += [SEPARATE_SLIP] if separate else []
    backs = {id(event): len(recorded) - i for i, event in enumerate(recorded)}
    for number, event in enumerate(written, 1):
        if separate:
            lines.append(f"[Message {number}]")
        if lines:
            event.slip = Slip(
                "\n".join(lines),
                REQUESTS_SOURCE,
                in_summary=True,
                meta={"requests": cut_off} if cut_off and number == 1 else {},
                back=backs.get(id(event), 1),
            )
        lines = []
    return [event.slip for event in written if event.slip is not None]


class AgentRequestsMixin:
    """Tell the model which messages it reads, and which work was cut off."""

    def _init_requests_state(self) -> None:
        # The turn and branch that "Send now" cut off, until the next message of the
        # user names its requests; ``(None,)`` when it was written on none.
        self._cut_off: tuple[Pair | None] | None = None
        # The places where others read the answer of this turn, and who asked there.
        self.read_along: dict[str, list[dict[str, Any]]] = {}
        # Names the places where others would read what it writes, set by whoever links
        # them, and whether it was told of them in this turn.
        self.open_places: Callable[[], list[str]] | None = None
        self.told_open_places = False

    def _open_requests(
        self, events: list[TriggerEvent], begun: int, cut: list[TriggerEvent]
    ) -> None:
        """Give the messages that open a turn their slips, and record these.

        The first ``begun`` of ``events`` began the turn, the others came late. ``cut``
        are the events that a stop left without an answer.
        """
        note_viewing(self, events)
        note_ways(self, events)
        note_readers(self, events, opens=True)
        note_listening(self, events)
        primary = events[0]
        if (primary.context or {}).get("rerun"):
            primary.context[QUOTES] = self._requests_of_turn()
            return
        opener = next((e for e in events[:begun] if e.type == "user_input"), None)
        recorded = [
            event
            for event in events
            if event.type in INPUT_TYPES and event is not primary
        ]
        if opener is not None:
            recorded = [opener, *(event for event in recorded if event is not opener)]
        told = None
        if any(
            e.type == "user_input" and not is_empty_content(e.content) for e in events
        ):
            told, self._cut_off = self._unfinished(cut), None
        for slip in attach_request_slips(events, recorded, cut_off=told):
            self._record_slip(slip)

    def _unfinished(self, cut: list[TriggerEvent]) -> list[str] | None:
        """The requests that were cut off, unless their turn is no longer part of the
        history; None when nothing was."""
        if self._cut_off is None:
            return None
        (pair,) = self._cut_off
        if pair is not None and pair not in self._live_pairs():
            return None
        quotes = [quote for event in cut for quote in self._quotes(event)]
        return [quote for quote in dict.fromkeys(quotes) if quote]

    def _note_cut_off(self, send_now: bool) -> None:
        """Remember what an interrupt leaves unfinished; a plain stop drops it."""
        if not send_now:
            self._cut_off = None
            return
        turn = self.running_turn
        left = turn.run[turn.answered :] if turn is not None else ()
        # An interrupted Drive is resumed by its dispatcher.
        if any(
            not (env.withdrawn or env.event.type.startswith("drive_")) for env in left
        ):
            self._cut_off = (self._slip_pair(),)

    def _quotes(self, event: TriggerEvent) -> list[str]:
        """The requests that an event stands for."""
        kept = (event.context or {}).get(QUOTES)
        return kept if kept is not None else [self._quote_event(event)]

    def _requests_of_turn(self) -> list[str]:
        """What an answer made anew is about: the requests that its turn was told to
        return to, and its own messages."""
        messages = self._messages_of_turn()
        told = [
            request
            for message in messages
            for slip in placed_slips(message.metadata)
            for request in slip.meta.get("requests") or ()
        ]
        return [*told, *(quote_request(message.content) for message in messages)]

    def _quote_event(self, event: TriggerEvent) -> str:
        if event.type in (EventType.TOOL_COMPLETE, EventType.STARTUP):
            return ""
        if is_inbound(event):
            return quote_request(format_events_for_context([event]))
        return quote_request(event.content)

    def _messages_of_turn(self) -> list[Any]:
        """The messages the running turn answers."""
        messages = self.controller.conversation.get_messages()
        opening = max(turn_opening_index(messages, self._turn_index), 0)
        return [m for m in messages[opening:] if is_answerable_message(m)]
