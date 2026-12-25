"""Turn driving for ``ExternalCreature``: the harness replaces KT's controller loop.

The event inbox, batching, session records, output captures, finalization and
output wiring are the agent's own; only the step that would run the
controller runs ``run_turn`` instead. Mid-turn input is handed to ``steer``
when declared, otherwise it stays queued and becomes the next turn. An
interrupt calls ``interrupt_turn`` when declared, otherwise it only marks the
turn and cancels the KT jobs the harness is awaiting.
"""

import asyncio
from dataclasses import replace
from typing import Any

from kohakuterrarium.core.agent.turn.output_wiring import TurnEnding
from kohakuterrarium.core.agent.turn.requests import (
    INPUT_TYPES,
    attach_request_slips,
)
from kohakuterrarium.core.controller.context import (
    format_events_for_context,
    message_slips,
)
from kohakuterrarium.core.conversation.sent_prompt import PROMPT
from kohakuterrarium.core.conversation.slips import slips_after_drop, slips_metadata
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.given.unseen import picture_place, picture_text
from kohakuterrarium.core.metrics_hook import metrics
from kohakuterrarium.core.slips.model import Slip
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.external.types import ExternalInput
from kohakuterrarium.external.unasked import Unasked
from kohakuterrarium.llm.message import (
    FilePart,
    ImagePart,
    TextPart,
    normalize_content_parts,
)
from kohakuterrarium.llm.recovery.refusal import refusal_of, stated_refusal
from kohakuterrarium.llm.stream.signs import observe_signs
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

IMAGE_OMITTED = "[image omitted: this creature does not accept images]"


class ExternalTurnMixin:
    """Run harness turns inside the agent's single event consumer."""

    host: Any
    output_router: Any
    controller: Any
    config: Any

    def _init_external_turn_state(self) -> None:
        self._external_turn_active = False
        self._external_interrupt_task: asyncio.Task | None = None
        self._steer_task: asyncio.Task | None = None
        # Placed with a turn that failed or ended before the harness took it.
        self._unread_slips: list[Slip] = []
        # What a turn that a plugin stopped before it began was to say.
        self._unasked: list[Unasked] = []

    def _external_input(self, event: TriggerEvent) -> ExternalInput | None:
        """Translate one KT event into harness input; ``None`` when it carries nothing."""
        ctx = event.context or {}
        answered = note = ""
        if event.type == "user_input":
            content: Any = event.content
        elif self.supports("triggers"):
            content = ctx.get("raw_content", event.content)
            answered = ctx.get("answered") or ""
            note = ctx.get("note") or ""
        else:
            content = format_events_for_context([event])
        parts = normalize_content_parts(content)
        if isinstance(parts, list):
            images = tuple(p for p in parts if isinstance(p, ImagePart))
            text = render_content_text([self._opened_there(p) for p in parts])
        else:
            images = ()
            text = render_content_text(content)
        if answered:
            text = f"{answered}\n{text}"
        if note:
            text = f"{text}\n{note}"
        images = images if self.supports("images") else ()
        if not text and not images:
            return None
        return ExternalInput(
            text=text,
            kind=event.type,
            images=images,
            source=str(ctx.get("source") or ctx.get("trigger_id") or ""),
            channel=str(ctx.get("channel") or ""),
            sender=str(ctx.get("sender") or ""),
            metadata=dict(ctx),
        )

    def _opened_there(self, part: Any) -> TextPart:
        """What the harness reads for a part: files, and pictures it does not take, by
        their place on this machine."""
        if isinstance(part, FilePart):
            return TextPart(text=self.controller.given.named(part))
        if not isinstance(part, ImagePart):
            return part
        if self.supports("images"):
            return TextPart(text="")
        place = picture_place(part, self.session_store)
        return TextPart(text=picture_text(part, place) if place else IMAGE_OMITTED)

    def _external_inputs(self, events: list[TriggerEvent]) -> list[ExternalInput]:
        inputs = []
        for event in events:
            item = self._external_input(event)
            if item is not None and event.slip is not None:
                text = f"{event.slip.text}\n\n{item.text}"
                item = replace(item, text=text)
            if item is not None:
                inputs.append(item)
        return inputs

    def _with_slips(self, inputs: list[ExternalInput]) -> list[ExternalInput]:
        """Put what waits for the model in front of the turn's first input."""
        if not inputs:
            return inputs
        record = self._sent_prompt(self._system_message())
        prompt_id = record.id if record is not None else ""
        again = [
            slip
            for slip in self._unread_slips
            if slip.source != PROMPT or slip.meta.get("of") == prompt_id
        ]
        self._unread_slips = [*again, *self.place_slips()]
        slips = [slip.text for slip in self._unread_slips]
        if not slips:
            return inputs
        first = inputs[0]
        text = "\n\n".join([*slips, first.text] if first.text else slips)
        return [replace(first, text=text), *inputs[1:]]

    def _mirror_user_message(self, controller: Any, events: list[TriggerEvent]) -> None:
        """Keep KT's transcript view (history API, snapshots) in step with the harness."""
        content = format_events_for_context(events)
        if not content:
            return
        slips = message_slips(events, content)
        if not self.supports("images") and isinstance(content, list):
            kept = [not isinstance(p, ImagePart) for p in content]
            slips = slips_after_drop(slips, kept)
            content = [part for part, keep in zip(content, kept) if keep]
            content = content or [TextPart(text=IMAGE_OMITTED)]
        controller.conversation.append(
            "user",
            content,
            metadata={**self._message_origin(events), **slips_metadata(slips)},
        )

    def _mirror_assistant_message(self, controller: Any) -> None:
        text = self.host.turn_text
        if text:
            controller.conversation.append("assistant", text)

    async def _process_batch_with_controller(
        self, events: list, controller
    ) -> TurnEnding:
        """Run one harness turn for the batch in place of the controller's rounds."""
        primary = events[0]
        inputs = self._external_inputs(events)
        self._mirror_user_message(controller, events)
        self._events_told = True
        await self.refresh_kept_notes()
        self.settle_system_prompt()
        inputs = self._with_slips(inputs)
        await self.output_router.emit(
            OutputEvent(
                type="processing_start",
                payload={"request_id": self._branch_request_id},
            )
        )
        if primary.type.startswith("drive_"):
            self._notify_drive_turn(primary)
        self.host._begin_turn()
        self.executor.begin_answer()
        stopped, failure = False, ""
        turn_task = asyncio.create_task(self._drive_external_turn(inputs))
        self._processing_task = turn_task
        try:
            await turn_task
        except asyncio.CancelledError:
            logger.info("External turn cancelled")
            stopped = True
        except Exception as e:
            error_type = type(e).__name__
            failure = f"{error_type}: {e}"
            self._record_rerun_execution_error(primary, e)
            logger.error("External turn error", error_type=error_type, error=str(e))
            metadata = {"error_type": error_type, "error": str(e)}
            if stated_refusal(e):
                refusal = replace(refusal_of(e, self.llm), again=True)
                metadata["refusal"] = refusal.to_dict()
                failure = refusal.plain()
            self.output_router.notify_activity(
                "processing_error", f"[{error_type}] {e}", metadata=metadata
            )
            metrics.observe_error("controller")
        finally:
            self._processing_task = None
        await self.host.end_turn(self.host.turn_end_reason or "done")
        self._last_turn_text = [self.host.turn_text] if self.host.turn_text else []
        self._mirror_assistant_message(controller)
        await self._save_harness_state()
        if stopped := self._note_stopped(primary, stopped):
            self._tell_interrupted()
        if self._turn_stopped:
            primary.context["turn_stopped"] = self._turn_stopped
        self._check_termination(self._last_turn_text)
        return TurnEnding(
            self.host.turn_text,
            failure=failure or self.host.turn_error,
            stopped=stopped,
        )

    async def _drive_external_turn(self, inputs: list[ExternalInput]) -> None:
        await self._ensure_harness_ready()
        await self._apply_pending_model()
        self.open_system_prompt()
        await self._prompt_taken()
        if not self._running:
            raise asyncio.CancelledError
        if not inputs or self._interrupt_requested:
            return
        turn = self._turn_index, self._branch_id
        waiting = [one for one in self._unasked if one.is_current(*turn)]
        if await self._stopped_by_plugin():
            # What came in front of the first input waits with it.
            self._unread_slips = []
            await self._keep_unasked([*waiting, *(Unasked(i, *turn) for i in inputs)])
            return
        await self._keep_unasked([])
        inputs = [*(one.item for one in waiting), *inputs]
        self._tell_new_conversation()
        self._external_turn_active = True
        if self.supports("steer"):
            self._steer_task = asyncio.create_task(self._steer_loop())
        self.host.waits()
        try:
            with observe_signs(self.host.hears):
                await self.run_turn(inputs)
            self._unread_slips = []
        finally:
            self._external_turn_active = False
            self.host.turn_is_over()
            steer_task, self._steer_task = self._steer_task, None
            if steer_task is not None:
                steer_task.cancel()
                await asyncio.gather(steer_task, return_exceptions=True)

    async def _steer_loop(self) -> None:
        """Hand input that arrives during the turn to ``steer``, unless its message
        was sent alone: then what waits opens the next turn."""
        inbox = self._event_inbox
        if self._active_event_run and self._active_event_run[0].alone:
            return
        while True:
            claimed = self._claim_foldable()
            if not claimed:
                await inbox.wait_put()
                continue
            events = [env.event for env in claimed]
            recorded = [event for event in events if event.type in INPUT_TYPES]
            attach_request_slips(events, recorded, working=True)
            inputs = self._external_inputs(events)
            if inputs:
                try:
                    await self.steer(inputs)
                except asyncio.CancelledError:
                    for envelope in claimed:
                        self._close_reply_capture(envelope.capture)
                    raise
                except Exception as exc:
                    inbox.put_front(claimed)
                    logger.warning(
                        "steer() failed; input waits for the next turn",
                        creature=self.config.name,
                        error=str(exc),
                    )
                    return
            await self._record_steered(claimed)

    async def _record_steered(self, claimed: list) -> None:
        """Attach steered envelopes to the running turn and record them like folded input."""
        self._join_claimed(claimed)
        events = [env.event for env in claimed]
        self._mirror_user_message(self.controller, events)
        await self._show_claimed(events)
        for event in events:
            if event.slip is not None:
                self._record_slip(event.slip)

    def _interrupt_active_turn(self) -> None:
        """Mark the turn interrupted, cancel awaited KT jobs, and ask the harness to stop."""
        already = self._interrupt_requested
        self._interrupt_requested = True
        self.controller._interrupted = True
        self._interrupt_fence_wakeup.set()
        self.host._cancel_jobs()
        if already or not self._external_turn_active or not self.supports("interrupt"):
            return
        self._external_interrupt_task = asyncio.create_task(self._ask_harness_to_stop())

    async def _ask_harness_to_stop(self) -> None:
        try:
            await self.interrupt_turn()
        except Exception as exc:
            logger.warning(
                "interrupt_turn() failed", creature=self.config.name, error=str(exc)
            )
