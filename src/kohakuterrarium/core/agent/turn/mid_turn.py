"""What joins a turn between two requests, and how it is shown and recorded.

User-facing entries retain distinct session records, while background completions
share a delivery banner.
"""

import asyncio
from functools import partial
from typing import Any

from kohakuterrarium.core.agent.tools.told import record_told
from kohakuterrarium.core.agent.turn.crossed import tell_crossed
from kohakuterrarium.core.agent.turn.inbound import (
    INPUT_EVENT,
    inbound_metadata,
    inbound_row,
    input_row,
    is_inbound,
    record_joined,
)
from kohakuterrarium.core.agent.turn.requests import (
    INPUT_TYPES,
    attach_request_slips,
)
from kohakuterrarium.core.agent.turn.steps.running import RunningTurn
from kohakuterrarium.core.controller.context import (
    event_slips,
    format_events_for_context,
    split_results,
    tool_feedback_metadata,
)
from kohakuterrarium.core.conversation.slips import slips_metadata
from kohakuterrarium.core.incoming.inbox import EventEnvelope
from kohakuterrarium.core.events import (
    EventType,
    TriggerEvent,
    create_tool_complete_event,
)
from kohakuterrarium.core.jobs.job import not_named, running_jobs, still_running
from kohakuterrarium.core.incoming.pending import pending_id_of
from kohakuterrarium.core.incoming.listening import note_listening
from kohakuterrarium.core.loop.host import Heard
from kohakuterrarium.core.tools.results import Piece
from kohakuterrarium.core.tools.results import joined as joined_pieces
from kohakuterrarium.core.incoming.viewing import note_viewing
from kohakuterrarium.core.incoming.readers import note_readers
from kohakuterrarium.core.incoming.ways import note_ways
from kohakuterrarium.llm.message import (
    Message,
    content_parts_to_dicts,
    create_message,
    join_user_contents,
    normalize_content_parts,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# What the creature has for the model besides results: answers of commands, and what
# went to its named outputs. The ``pieces`` are in the context of the event.
FEEDBACK = "feedback"


def to_serializable_content(content: Any) -> Any:
    """Convert a user_input content payload into a JSON-serializable
    form for the WS sink + SQLite event store.

    ``normalize_content_parts`` (called by ``create_user_input_event``)
    turns list-of-dict WS input into typed ``[TextPart, ImagePart, ...]``
    dataclass instances. Those are fine for in-memory conversation /
    LLM consumption but break ``ws.send_json`` (TypeError) and msgpack
    serialization. Strings pass through; lists of ContentPart get
    routed through ``content_parts_to_dicts``; anything else (already
    a list of dicts, a plain string, etc.) passes through unchanged.
    """
    if content is None or isinstance(content, str):
        return content
    if isinstance(content, list):
        return content_parts_to_dicts(content)
    return content


def _user_message(content: Any, metadata: dict[str, Any]) -> Message:
    return create_message("user", normalize_content_parts(content), metadata=metadata)


class AgentMidTurnMixin:
    """Take events and the ends of calls into the running turn."""

    running_turn: RunningTurn | None

    def _join_claimed(self, claimed: list[EventEnvelope]) -> None:
        """Make claimed envelopes part of the running turn."""
        turn = self.running_turn
        tell_crossed(self, [env.event for env in claimed])
        turn.run.extend(claimed)
        for env in claimed:
            self._attach_capture(turn, env.capture)
            # A completion in this turn needs no follow-up turn of its own, so its
            # output wiring is not deferred any longer.
            if env.event.type == EventType.TOOL_COMPLETE:
                self._turn_dispatched_bg.discard(env.event.job_id or "")

    async def _write_joined(
        self, turn: RunningTurn, heard: Heard, also: list[EventEnvelope]
    ) -> list[Message]:
        """The messages between two requests of a turn.

        First what the creature tells itself, then what others said, what came
        meanwhile by itself, and last what came of the calls that stand in the text of the answer.
        """
        fold = partial(self._fold_claimed, turn)
        told = [env for env in heard.events if env.internal]
        feedback = [env for env in told if env.event.type == FEEDBACK]
        messages: list[Message] = []
        for env in told:
            if env.event.type != FEEDBACK:
                messages += await fold([env], working=True)
        claimed = [env for env in heard.events if not env.internal]
        if claimed:
            await self._keep_waiting_given()
            claimed += self._claim_late(turn, also)
        joined: list[Message] = []
        while claimed:
            joined += await fold(claimed, working=heard.busy or bool(joined))
            if any(env.event.type == EventType.USER_INPUT for env in claimed):
                # What the user says gets an answer of its own.
                turn.half_answer = []
            await self._keep_waiting_given()
            claimed = self._claim_late(turn, also)
        messages += joined
        pieces = [piece for env in feedback for piece in env.event.context["pieces"]]
        if turn.stopping or turn.failure:
            return [*messages, *self.results_in_text(heard.ended)]
        return [*messages, *self._feedback(pieces, heard, goes_on=bool(messages))]

    def _claim_late(
        self, turn: RunningTurn, also: list[EventEnvelope]
    ) -> list[EventEnvelope]:
        """Have what waits now join the turn whose messages are written."""
        late = [] if turn.stopping else self._claim(self._event_inbox.envelopes())
        self._join_claimed(late)
        for env in late:
            env.taken = True
        also += late
        return late

    def _feedback(
        self, pieces: list[Piece], heard: Heard, *, goes_on: bool
    ) -> list[Message]:
        """What a model reads of the round that has ended, when it calls in its text.

        That a call was started in the background is told along with something else;
        it brings no request of its own.
        """
        in_text = [call for call in heard.moved if not call.call_id]
        moved = [call for call in in_text if call.was_moved]
        pieces = [*pieces, *(call.ending.block() for call in heard.ended)]
        pieces += [call.word for call in moved]
        if not pieces and not goes_on:
            return []
        begun = [call for call in in_text if not call.was_moved]
        pieces += [call.word for call in begun]
        if not pieces:
            return []
        ended = [call.job_id for call in heard.ended]
        running = [call.job_id for call in (*moved, *begun)]
        return self.controller.messages_of(
            [
                create_tool_complete_event(
                    job_id="batch",
                    content=joined_pieces(pieces),
                    exit_code=0,
                    error=None,
                    jobs=ended,
                    running=running,
                )
            ]
        )

    async def _fold_claimed(
        self, turn: RunningTurn, claimed: list[EventEnvelope], *, working: bool
    ) -> list[Message]:
        """The messages for ``claimed``, each of which is shown and recorded.

        The results of finished jobs are one message, what others said the next.
        """
        drained: list[TriggerEvent] = [env.event for env in claimed]
        pairs = [(evt, self._resolve_injected_content(evt)) for evt in drained]
        contents = {id(evt): content or "" for evt, content in pairs}
        # Empty events cannot form a meaningful user message.
        pairs = [(evt, c) for evt, c in pairs if c is not None and c != ""]
        if not pairs:
            await self._show_claimed(drained, record_inputs=False, contents=contents)
            return []
        joining = [evt for evt, _ in pairs]
        self._note_turn_events(joining)
        recorded = [evt for evt in joining if evt.type in INPUT_TYPES]
        slips = attach_request_slips(joining, recorded, working=working)
        results, others = split_results(joining)
        messages = []
        if results:
            messages.append(self._message_of_results(results, contents))
        if others:
            combined, starts = join_user_contents([contents[id(e)] for e in others])
            metadata = {
                "origin_known": False,
                **inbound_metadata(others),
                **slips_metadata(event_slips(others, starts)),
            }
            messages.append(_user_message(combined, metadata))
        kept = {id(evt) for evt in joining}
        await self._show_claimed(
            [evt for evt in drained if evt.type not in INPUT_TYPES or id(evt) in kept],
            contents=contents,
        )
        for slip in slips:
            self._record_slip(slip)
        note_viewing(self, joining)
        note_ways(self, joining)
        note_readers(self, joining)
        note_listening(self, joining)
        logger.info(
            "Events joined the running turn",
            count=len(drained),
            turn_index=self._turn_index,
        )
        return messages

    def _message_of_results(
        self, results: list[TriggerEvent], contents: dict[int, Any]
    ) -> Message:
        """The results of background jobs, with the names of the jobs that still run."""
        combined = join_user_contents([contents[id(evt)] for evt in results])[0]
        # A single completion arriving while siblings still run reads
        # as "the others failed" without explicit status.
        hint = self._still_running(self.controller.conversation.get_messages())
        if hint and isinstance(combined, str):
            combined = f"{combined}\n\n{hint}"
        elif hint:
            combined = [*combined, {"type": "text", "text": f"\n\n{hint}"}]
        message = _user_message(
            combined,
            {
                "origin_known": False,
                "delivered": True,
                **tool_feedback_metadata(results),
            },
        )
        record_told(self, message, jobs=[evt.job_id for evt in results if evt.job_id])
        return message

    async def _show_claimed(
        self,
        events: list[TriggerEvent],
        *,
        primary: TriggerEvent | None = None,
        opener: TriggerEvent | None = None,
        record_inputs: bool = True,
        contents: dict[int, Any] | None = None,
    ) -> None:
        """Record and show each event a turn has taken, in the order they arrived.

        An input gets its record and its own frame, a message from elsewhere one
        record that holds its text and its notice; these records are written
        together before the first is shown. All completions share one banner at
        the place of the first. ``primary`` was already shown as the turn's
        input; ``opener`` is the input recorded as the start of the turn.
        ``contents`` maps ``id(event)`` to the text the model reads, if made.
        """
        self._publish_waiting()
        frames = {
            id(evt): self._input_frame(evt)
            for evt in events
            if record_inputs and evt.type in INPUT_TYPES and evt is not primary
        }
        rows: dict[int, dict | None] = {}
        for evt in events:
            if id(evt) in frames and evt is not opener:
                rows[id(evt)] = input_row(self, evt, frames[id(evt)]["content"])
            elif evt.type not in INPUT_TYPES and is_inbound(evt):
                rows[id(evt)] = inbound_row(self, evt, (contents or {}).get(id(evt)))
        recorded: bool | None = None
        banner_shown = False
        for evt in events:
            if evt.type == EventType.TOOL_COMPLETE:
                if not banner_shown:
                    self._emit_batch_background_banner(events)
                banner_shown = True
                continue
            if recorded is None:
                recorded = await record_joined(self, [r for r in rows.values() if r])
            if evt.notice is not None:
                shown = dict(evt.notice.metadata)
                if recorded and evt.type not in INPUT_TYPES and rows.get(id(evt)):
                    shown["logged"] = True
                self.output_router.notify_activity(
                    evt.notice.activity, evt.notice.detail, metadata=shown
                )
            if id(evt) in frames:
                self.output_router.notify_activity(
                    INPUT_EVENT, "", metadata=frames[id(evt)]
                )
                await asyncio.sleep(0)

    def _input_frame(self, evt: TriggerEvent) -> dict[str, Any]:
        """What clients need to show an input that joined and to unqueue it."""
        frame = {
            "content": to_serializable_content(self._resolve_injected_content(evt)),
            "turn_index": self._turn_index,
            "branch_id": self._branch_id,
        }
        if pending_id := pending_id_of(evt):
            frame["pending_id"] = pending_id
        return frame

    def _resolve_injected_content(self, evt: TriggerEvent) -> Any:
        """What the model reads of an event that joins a turn; None for nothing."""
        if evt.type == "user_input":
            return evt.content
        if evt.type == "tool_complete":
            formatted = format_events_for_context([evt])
            if isinstance(formatted, list):
                return content_parts_to_dicts(formatted)
            return formatted
        # Fall-back chain — prompt_override → content → a bracketed
        # label keyed on whatever id the event carried.
        if evt.prompt_override:
            if isinstance(evt.content, list):
                formatted = format_events_for_context([evt])
                if isinstance(formatted, list):
                    return content_parts_to_dicts(formatted)
                return formatted
            return evt.prompt_override
        if evt.content:
            return evt.content
        trigger_id = evt.context.get("trigger_id", "?") if evt.context else "?"
        if evt.type == "trigger":
            return f"[trigger fired: {trigger_id}]"
        return f"[{evt.type} event: {trigger_id}]"

    def _still_running(self, messages: list[Any]) -> str:
        """The background jobs whose results are to come and that the newest results
        in ``messages`` do not name."""
        jobs = [job for job in running_jobs(self) if not job.answered]
        return still_running(not_named(jobs, messages))
