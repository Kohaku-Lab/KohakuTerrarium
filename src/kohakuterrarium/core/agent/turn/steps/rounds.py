"""The requests of a turn: one answer of the model after the other."""

import asyncio
from typing import Any

from kohakuterrarium.core.agent.model_room import (
    called_in_vain,
    follow_model_server,
    tell_what_was_missing,
)
from kohakuterrarium.core.agent.turn.mid_turn import FEEDBACK
from kohakuterrarium.core.agent.turn.steps.running import RunningTurn
from kohakuterrarium.core.asyncio_compat import request_cancellation
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.incoming.startup_output import output_turn
from kohakuterrarium.core.loop.calls import ModelCall
from kohakuterrarium.core.loop.host import Request
from kohakuterrarium.core.metrics_hook import metrics
from kohakuterrarium.core.recovery.broken_answer import lost_call_event
from kohakuterrarium.core.recovery.outage import Woken, service_back_event
from kohakuterrarium.core.spoken import SpokenText
from kohakuterrarium.errors import ResponseStreamError, UnusableResponseError
from kohakuterrarium.llm.message import (
    ASSISTANT_STATE_KEYS,
    Message,
)
from kohakuterrarium.llm.recovery.outage import passing_fault
from kohakuterrarium.parsing import (
    AssistantImageEvent,
    CommandResultEvent,
    SubAgentCallEvent,
    TextEvent,
    ToolCallEvent,
)
from kohakuterrarium.session.pearls.generated import keep_answered_picture
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

refusal_of = deferred("kohakuterrarium.llm.recovery.refusal:refusal_of")
logger = get_logger(__name__)


class AgentRoundsMixin:
    """Ask the model, start what it calls, and wait while its service does not answer."""

    running_turn: RunningTurn | None

    async def ask_model(self, request: Request) -> None:
        """Send the conversation, unless the turn has to end here."""
        turn = self.running_turn
        try:
            with turn.waits.inside():
                if turn.requests == 0:
                    if self._mcp_start is not None:
                        await self._mcp_start.wait()
                    await follow_model_server(self)
                    self.controller.round_begun_at = None
                else:
                    self._compact_if_due()
                turn.requests += 1
                if await self._may_not_ask(turn):
                    request.not_asked()
                    return
                await self._run_round(turn, request)
        except Exception as exc:
            self._note_failure(turn, exc)
            request.failed(None)
        finally:
            self.controller.answer_stands.set()

    async def _may_not_ask(self, turn: RunningTurn) -> bool:
        if turn.stopping or turn.broke is not None or not self._running:
            return True
        return await self._stopped_by_plugin() or self._tokens_used_up()

    def stop_asking(self, task: "asyncio.Task[None]") -> None:
        """End a request, or the wait for the model's service."""
        if self.running_turn is not None:
            self.running_turn.tries.answered()
        request_cancellation(task)

    async def _run_round(self, turn: RunningTurn, request: Request) -> None:
        """One answer of the model; its calls start as soon as they are written."""
        controller = self.controller
        self._reset_output_state()
        words = SpokenText()
        calls: list[ModelCall] = []
        controller.on_said = request.said
        self.executor.begin_answer()
        events = controller.run_once()
        try:
            async for event in events:
                match event:
                    case ToolCallEvent() | SubAgentCallEvent():
                        words.part()
                        wrote = event.raw
                        call = await self._start_call(event)
                        calls.append(call)
                        request.called(call, wrote)
                    case CommandResultEvent():
                        self._notify_command_result(event)
                        self._command_answers.heard(event)
                    case _:
                        await self._route(event, words)
        except asyncio.CancelledError:
            await controller.tell_cut_answer()
            raise
        except Exception as exc:
            if exc is not controller.model_fault:
                raise
            self._add_round(turn, words.parts)
            turn.half_answer += words.parts
            turn.fault = exc
            if not words.parts:
                controller.round_begun_at = len(controller.conversation)
            request.failed(controller.answer, may_pass=True)
            return
        finally:
            await events.aclose()
            self._emit_lost_usage(controller)
        turn.tries.answered()
        lost = turn.broken_answers.answered("".join(words.parts), called=bool(calls))
        tell_what_was_missing(self)
        self._add_round(turn, words.parts)
        # Output wires carry the last round alone.
        self._last_turn_text = [*turn.half_answer, *words.parts]
        turn.half_answer = []
        self._emit_token_usage(controller)
        self._emit_assistant_reasoning(controller)
        unfinished = any(call.is_awaited for call in calls)
        if not self._check_termination(words.parts, unfinished=unfinished):
            await self._flush_output()
            if lost:
                self._have_read(lost_call_event(lost))
            self._tell_model_more(
                turn, said=bool("".join(words.parts).strip() or calls)
            )
        request.done(controller.answer)

    async def _route(self, event: Any, words: SpokenText) -> None:
        if isinstance(event, TextEvent):
            words.add(event.text)
            self._command_answers.spoke(event.text)
        await self.output_router.route(event)
        if isinstance(event, AssistantImageEvent):
            await keep_answered_picture(self, event)

    @staticmethod
    def _add_round(turn: RunningTurn, words: list[str]) -> None:
        """Add an answer to what the turn said, as a new message unless it goes on from
        one that broke off."""
        if not turn.half_answer:
            turn.said.part()
        for piece in words:
            turn.said.add(piece)

    def _tell_model_more(self, turn: RunningTurn, *, said: bool) -> None:
        """Have the model read what its answer brought besides results: what went to its
        named outputs, answers of commands, or that it thought of a call and made none.
        """
        pieces = [
            piece
            for piece in (
                self.output_router.get_output_feedback(),
                self._command_answers.take(),
            )
            if piece
        ]
        if pieces:
            self._have_read(TriggerEvent(FEEDBACK, context={"pieces": pieces}))
            return
        waiting = self._event_inbox.envelopes()
        if said or turn.looked_again or self._claim(waiting, ending=True):
            return
        if (wanted := called_in_vain(self)) is not None:
            turn.looked_again = True
            self._have_read(wanted)

    async def wait_for_service(self) -> str:
        """Wait after a request that failed, until its service may be asked again.

        A model whose call or thought was cut at the output limit is told so and asked
        at once.
        """
        turn, controller = self.running_turn, self.controller
        if turn.broken_answers.may_go_on(turn.fault):
            # What the model says next is a message of its own.
            turn.half_answer = []
            self._have_read(turn.broken_answers.event(turn.fault))
            return "time"
        with turn.waits.inside():
            woken = await turn.tries.again(
                turn.fault, controller.llm, at_once=controller.repeat_is_due
            )
        if woken is None:
            self._note_failure(turn, turn.fault)
            return "gave_up"
        if self.controller.answer is not None:
            self._have_read(service_back_event())
        return "new_model" if woken is Woken.MODEL else "time"

    def stopped_answer(self, text: str, call_ids: list[str]) -> Message | None:
        """What stays of an answer that was cut short."""
        return self.controller.stopped_answer(text, call_ids)

    def _note_failure(self, turn: RunningTurn, exc: Exception) -> None:
        """Show why a turn failed, and keep it for those who wait for the turn."""
        controller = self.controller
        by_model = exc is controller.model_fault
        error_type, error = type(exc).__name__, str(exc)
        self._record_rerun_execution_error(turn.primary, exc)
        logger.error("Processing error", error_type=error_type, error=error)
        metadata: dict[str, Any] = {"error_type": error_type, "error": error}
        turn.failure = f"{error_type}: {error}"
        if by_model:
            if passing_fault(exc) is not None:
                metadata["passing"] = True
            if (provider := turn.tries.waiting_off) is not None:
                metadata["waiting_off"] = provider
            if (returns_at := self.outage.returns_at(exc)) is not None:
                metadata["returns_at"] = returns_at
            if (refusal := refusal_of(exc, controller.llm)) is not None:
                metadata["refusal"] = refusal.to_dict()
                turn.failure = refusal.plain()
        if isinstance(exc, (ResponseStreamError, UnusableResponseError)):
            turn.publishes = False
            metadata["response_outcome"] = exc.response_outcome
        self.output_router.notify_activity(
            "processing_error", f"[{error_type}] {error}", metadata=metadata
        )
        metrics.observe_error("controller")

    def _emit_assistant_reasoning(self, controller: Any) -> None:
        """Publish the latest LLM round's reasoning to output consumers."""
        fields = getattr(controller.llm, "last_assistant_extra_fields", {}) or {}
        reasoning = {
            key: fields[key]
            for key in ASSISTANT_STATE_KEYS
            if fields.get(key) not in (None, "", [], {})
        }
        if reasoning:
            turn_index, branch_id, _ = output_turn(self)
            self.output_router.notify_activity(
                "assistant_reasoning",
                f"turn {turn_index} assistant reasoning",
                metadata={
                    **reasoning,
                    "turn_index": turn_index,
                    "branch_id": branch_id,
                },
            )

    def _compact_if_due(self) -> None:
        """Have a large context compacted in the background, while the turn goes on."""
        if self.compact_manager is not None:
            self.compact_manager.compact_if_due()


__all__ = ["AgentRoundsMixin"]
