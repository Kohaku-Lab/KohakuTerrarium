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

from kohakuterrarium.core.agent.turn.inbound import is_inbound, record_inbound
from kohakuterrarium.core.agent.turn.mid_turn import _to_serializable_content
from kohakuterrarium.core.controller.context import format_events_for_context
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.metrics_hook import metrics
from kohakuterrarium.core.pending_input import pending_id_of
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.external.types import ExternalInput
from kohakuterrarium.llm.message import (
    FilePart,
    ImagePart,
    TextPart,
    normalize_content_parts,
)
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

    def _external_input(self, event: TriggerEvent) -> ExternalInput | None:
        """Translate one KT event into harness input; ``None`` when it carries nothing."""
        ctx = event.context or {}
        if event.type == "user_input":
            content: Any = event.content
        elif self.supports("triggers"):
            content = ctx.get("raw_content", event.content)
        else:
            content = format_events_for_context([event])
        parts = normalize_content_parts(content)
        if isinstance(parts, list):
            images = tuple(p for p in parts if isinstance(p, ImagePart))
            text = render_content_text(
                [p for p in parts if not isinstance(p, ImagePart)]
            )
        else:
            images = ()
            text = render_content_text(content)
        if images and not self.supports("images"):
            text = f"{text}\n{IMAGE_OMITTED}" if text else IMAGE_OMITTED
            images = ()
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

    def _external_inputs(self, events: list[TriggerEvent]) -> list[ExternalInput]:
        inputs = (self._external_input(event) for event in events)
        return [item for item in inputs if item is not None]

    def _with_slips(self, inputs: list[ExternalInput]) -> list[ExternalInput]:
        """Put what waits for the model in front of the turn's first input."""
        if not inputs:
            return inputs
        slips = [slip.text for slip in self.place_slips()]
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
        if not self.supports("images") and isinstance(content, list):
            content = [p for p in content if not isinstance(p, (ImagePart, FilePart))]
            content = content or [TextPart(text=IMAGE_OMITTED)]
        controller.conversation.append(
            "user", content, metadata=self._message_origin(events)
        )

    def _mirror_assistant_message(self, controller: Any) -> None:
        text = self.host.turn_text
        if text:
            controller.conversation.append("assistant", text)

    async def _process_batch_with_controller(self, events: list, controller) -> None:
        """Run one harness turn for the batch; finalize it like a controller turn."""
        primary = events[0]
        self._clear_rerun_execution_error(primary)
        self._prepare_processing_cycle(primary, controller)
        inputs = self._external_inputs(events)
        self._mirror_user_message(controller, events)
        inputs = self._with_slips(inputs)
        await self.output_router.emit(
            OutputEvent(
                type="processing_start",
                payload={"request_id": self._branch_request_id},
            )
        )
        if primary.type.startswith("drive_"):
            self._notify_drive_turn(primary)
        if any(env.withdrawn for env in getattr(self, "_active_event_run", None) or []):
            self._interrupt_active_turn()
        self.host._begin_turn()
        turn_task = asyncio.create_task(self._drive_external_turn(inputs))
        self._processing_task = turn_task
        try:
            await turn_task
        except asyncio.CancelledError:
            logger.info("External turn cancelled")
            self.output_router.notify_activity(
                "interrupt", "[system] Processing interrupted"
            )
        except Exception as e:
            error_type = type(e).__name__
            self._record_rerun_execution_error(primary, e)
            logger.error("External turn error", error_type=error_type, error=str(e))
            self.output_router.notify_activity(
                "processing_error",
                f"[{error_type}] {e}",
                metadata={"error_type": error_type, "error": str(e)},
            )
            metrics.observe_error("controller")
        finally:
            self._processing_task = None
        await self.host.end_turn(self.host.turn_end_reason or "done")
        self._last_turn_text = [self.host.turn_text] if self.host.turn_text else []
        self._mirror_assistant_message(controller)
        await self._save_harness_state()
        if self._interrupt_requested and not any(
            env.withdrawn for env in getattr(self, "_active_event_run", None) or []
        ):
            primary.context["interrupted_by_user"] = True
            self.output_router.notify_activity(
                "interrupt", "[system] Processing interrupted"
            )
        await self._finalize_processing(primary, controller, list(self._last_turn_text))

    async def _drive_external_turn(self, inputs: list[ExternalInput]) -> None:
        await self._ensure_harness_ready()
        await self._apply_pending_model()
        if not inputs or self._interrupt_requested:
            return
        self._external_turn_active = True
        if self.supports("steer"):
            self._steer_task = asyncio.create_task(self._steer_loop())
        try:
            await self.run_turn(inputs)
        finally:
            self._external_turn_active = False
            steer_task, self._steer_task = self._steer_task, None
            if steer_task is not None:
                steer_task.cancel()
                await asyncio.gather(steer_task, return_exceptions=True)

    async def _steer_loop(self) -> None:
        """Hand input that arrives during the turn to ``steer``."""
        inbox = self._event_inbox
        while True:
            claimed = inbox.drain_foldable()
            if not claimed:
                await inbox.wait_put()
                continue
            inputs = self._external_inputs([env.event for env in claimed])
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
        active_run = getattr(self, "_active_event_run", None)
        if active_run is not None:
            active_run.extend(claimed)
        captures = getattr(self, "_active_event_captures", None)
        events = [env.event for env in claimed]
        for envelope in claimed:
            capture = envelope.capture
            if capture is None or captures is None:
                continue
            if isinstance(capture, ReplyCapture):
                self._attach_claimed_capture(capture)
            elif capture not in captures:
                captures.append(capture)
                self.output_router.add_secondary(capture)
        self._emit_batch_background_banner(events)
        self._mirror_user_message(self.controller, events)
        for event in events:
            if event.type not in ("user_input", "trigger"):
                if is_inbound(event):
                    await record_inbound(self, event)
                continue
            content = _to_serializable_content(self._resolve_injected_content(event))
            pending_id = pending_id_of(event)
            await self._record_injected_input_event(content, pending_id=pending_id)
            metadata = {
                "content": content,
                "turn_index": self._turn_index,
                "branch_id": self._branch_id,
            }
            if pending_id:
                metadata["pending_id"] = pending_id
            self.output_router.notify_activity(
                "user_input_injected", "", metadata=metadata
            )
            await asyncio.sleep(0)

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
