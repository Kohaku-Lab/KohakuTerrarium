"""Turn driving for ``ExternalCreature``: the harness replaces the requests to a model.

The event inbox, batching, session records, output captures, finalization and
output wiring are the agent's own; the one request of a turn runs ``run_turn``
instead of the controller. Mid-turn input is handed to ``steer``
when declared, otherwise it stays queued and becomes the next turn. An
interrupt calls ``interrupt_turn`` when declared, otherwise it only marks the
turn and cancels the KT jobs the harness is awaiting.
"""

import asyncio
from dataclasses import replace
from typing import Any

from kohakuterrarium.core.agent.turn.requests import (
    INPUT_TYPES,
    attach_request_slips,
)
from kohakuterrarium.core.agent.turn.steps.running import RunningTurn
from kohakuterrarium.core.asyncio_compat import request_cancellation
from kohakuterrarium.core.controller.context import (
    format_events_for_context,
    message_slips,
)
from kohakuterrarium.core.conversation.sent_prompt import PROMPT
from kohakuterrarium.core.conversation.slips import slips_metadata
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.given.files import with_bytes
from kohakuterrarium.core.incoming.inbox import EventEnvelope
from kohakuterrarium.core.incoming.pointing import is_pointing
from kohakuterrarium.core.loop.host import Request
from kohakuterrarium.core.metrics_hook import metrics
from kohakuterrarium.core.slips.model import Slip
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.external.types import ExternalInput
from kohakuterrarium.external.unasked import Unasked
from kohakuterrarium.llm.message import (
    FilePart,
    ImagePart,
    Message,
    TextPart,
    create_message,
    normalize_content_parts,
)
from kohakuterrarium.llm.recovery.refusal import refusal_of, stated_refusal
from kohakuterrarium.llm.stream.signs import observe_signs
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class ExternalTurnMixin:
    """Run harness turns where the loop of the agent asks its model."""

    # Whether the text of an input names its files; else they are only in ``files``.
    tells_files = True

    host: Any
    output_router: Any
    controller: Any
    config: Any

    def _init_external_turn_state(self) -> None:
        self._external_turn_active = False
        # What the running turn has for the harness.
        self._inputs: list[ExternalInput] = []
        # Set when something else waits than before.
        self._arrivals = asyncio.Event()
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
        images = files = ()
        if isinstance(parts, list):
            images = tuple(p for p in parts if isinstance(p, ImagePart))
            kinds = FilePart if self.supports("images") else (FilePart, ImagePart)
            is_file = [isinstance(p, kinds) and not is_pointing(p) for p in parts]
            files = tuple(p for p, named in zip(parts, is_file) if named)
            told = parts
            if not self.tells_files:
                told = [p for p, named in zip(parts, is_file) if not named]
            text = render_content_text([self._opened_there(p) for p in told])
        else:
            text = render_content_text(content)
        if answered:
            text = f"{answered}\n{text}"
        if note:
            text = f"{text}\n{note}"
        images = images if self.supports("images") else ()
        if not (text or images or files):
            return None
        return ExternalInput(
            text=text,
            kind=event.type,
            images=images,
            source=str(ctx.get("source") or ctx.get("trigger_id") or ""),
            channel=str(ctx.get("channel") or ""),
            sender=str(ctx.get("sender") or ""),
            metadata=dict(ctx),
            files=files,
        )

    def _opened_there(self, part: Any) -> TextPart:
        """What the harness reads for a part: files, and pictures it does not take, by
        their place on this machine."""
        if isinstance(part, ImagePart) and self.supports("images"):
            return TextPart(text="")
        if not isinstance(part, (FilePart, ImagePart)):
            return part
        return TextPart(text=self.controller.given.named(part))

    async def _with_pictures(self, inputs: list[ExternalInput]) -> list[ExternalInput]:
        """``inputs`` with the bytes of their pictures: a harness opens no address of KT."""

        def filled(item: ExternalInput) -> ExternalInput:
            store = self.session_store
            images = tuple(with_bytes(image, store) for image in item.images)
            return replace(item, images=images)

        if not any(item.images for item in inputs):
            return inputs
        return await asyncio.to_thread(lambda: [filled(item) for item in inputs])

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
        record = self._sent_prompt()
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

    def _mirrored(self, events: list[TriggerEvent]) -> list[Message]:
        """The message that keeps KT's transcript view (history API, snapshots) in step
        with what the harness is told."""
        content = format_events_for_context(events)
        if not content:
            return []
        slips = message_slips(events, content)
        if not self.supports("images") and isinstance(content, list):
            content = [
                self._opened_there(p) if isinstance(p, ImagePart) else p
                for p in content
            ]
        metadata = {**self._message_origin(events), **slips_metadata(slips)}
        parts = normalize_content_parts(content)
        return [create_message("user", parts, metadata=metadata)]

    # ── the turn, as its loop asks for it ───────────────────────────

    async def _messages_that_open(self, events: list[TriggerEvent]) -> list[Message]:
        """Take the events for the harness, and give what the transcript has of them."""
        inputs = self._external_inputs(events)
        messages = self._mirrored(events)
        await self.refresh_kept_notes()
        self.settle_system_prompt()
        self._note_turn_events(events)
        self._inputs = inputs
        return messages

    def choose_events(
        self, at: str, offered: list[EventEnvelope]
    ) -> list[EventEnvelope]:
        """What opens a turn; what comes later is steered into it or waits."""
        return super().choose_events(at, offered) if at == "idle" else []

    async def ask_model(self, request: Request) -> None:
        """Run one harness turn in place of the controller's rounds."""
        turn, host = self.running_turn, self.host
        turn.requests += 1
        if turn.broke is not None:
            request.not_asked()
            return
        host._begin_turn()
        self.executor.begin_answer()
        failed = False
        try:
            with turn.waits.inside():
                await self._drive_external_turn(turn)
        except asyncio.CancelledError:
            logger.info("External turn cancelled")
        except Exception as exc:
            failed = True
            self._note_harness_fault(turn, exc)
        await host.end_turn(host.turn_end_reason or "done")
        self._last_turn_text = [host.turn_text] if host.turn_text else []
        turn.said.add(host.turn_text)
        turn.failure = turn.failure or host.turn_error
        answer = create_message("assistant", host.turn_text) if host.turn_text else None
        if turn.stopping and answer is not None:
            self.controller.conversation.append_message(answer)
        await self._save_harness_state()
        self._check_termination(self._last_turn_text)
        if failed:
            request.failed(answer)
        else:
            request.done(answer)

    def _note_harness_fault(self, turn: RunningTurn, exc: Exception) -> None:
        """Show why the harness failed, and keep it for those who wait for the turn."""
        error_type, error = type(exc).__name__, str(exc)
        turn.failure = f"{error_type}: {error}"
        self._record_rerun_execution_error(turn.primary, exc)
        logger.error("External turn error", error_type=error_type, error=error)
        metadata = {"error_type": error_type, "error": error}
        if stated_refusal(exc):
            refusal = replace(refusal_of(exc, self.llm), again=True)
            metadata["refusal"] = refusal.to_dict()
            turn.failure = refusal.plain()
        self.output_router.notify_activity(
            "processing_error", f"[{error_type}] {error}", metadata=metadata
        )
        metrics.observe_error("controller")

    def stopped_answer(self, text: str, call_ids: list[str]) -> Message | None:
        """Nothing: the harness ends its answer by itself, and it is kept then."""
        return None

    def stop_asking(self, task: "asyncio.Task[None]") -> None:
        """Cancel the KT jobs the harness awaits and ask it to stop; its turn ends when
        it has, or at once when the creature itself stops."""
        self.host._cancel_jobs()
        if not self._running:
            request_cancellation(task)
        if self._external_turn_active and self.supports("interrupt"):
            self._external_interrupt_task = asyncio.create_task(
                self._ask_harness_to_stop()
            )

    async def _drive_external_turn(self, turn: RunningTurn) -> None:
        await self._ensure_harness_ready()
        self._inputs = self._with_slips(self._inputs)
        await self._apply_pending_model()
        self.open_system_prompt()
        await self._prompt_taken()
        inputs, self._inputs = self._inputs, []
        if not inputs or turn.stopping or not self._running:
            return
        place = self._turn_index, self._branch_id
        waiting = [one for one in self._unasked if one.is_current(*place)]
        if await self._stopped_by_plugin():
            # What came in front of the first input waits with it.
            self._unread_slips = []
            await self._keep_unasked([*waiting, *(Unasked(i, *place) for i in inputs)])
            return
        await self._keep_unasked([])
        inputs = [*(one.item for one in waiting), *inputs]
        inputs = await self._with_pictures(inputs)
        self._tell_new_conversation()
        self._external_turn_active = True
        if self.supports("steer"):
            self._steer_task = asyncio.create_task(self._steer_loop(turn))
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

    def queue_changed(self) -> None:
        super().queue_changed()
        self._arrivals.set()

    async def _steer_loop(self, turn: RunningTurn) -> None:
        """Hand input that arrives during the turn to ``steer``, unless its message
        was sent alone: then what waits opens the next turn."""
        if turn.run[0].alone:
            return
        while True:
            self._arrivals.clear()
            claimed = self._claim(self._event_inbox.envelopes())
            if not claimed:
                await self._arrivals.wait()
                continue
            for env in claimed:
                env.taken = True
            events = [env.event for env in claimed]
            recorded = [event for event in events if event.type in INPUT_TYPES]
            attach_request_slips(events, recorded, working=True)
            inputs = self._external_inputs(events)
            if inputs:
                try:
                    await self.steer(await self._with_pictures(inputs))
                except asyncio.CancelledError:
                    self._event_inbox.drop(claimed, "interrupted")
                    for envelope in claimed:
                        self._close_reply_capture(envelope.capture)
                    raise
                except Exception as exc:
                    for env in claimed:
                        env.taken = False
                    logger.warning(
                        "steer() failed; input waits for the next turn",
                        creature=self.config.name,
                        error=str(exc),
                    )
                    return
            await self._record_steered(claimed)

    async def _record_steered(self, claimed: list[EventEnvelope]) -> None:
        """Attach steered envelopes to the running turn and record them like folded input."""
        self._join_claimed(claimed)
        self._event_inbox.take_out(claimed)
        events = [env.event for env in claimed]
        self._note_turn_events(events)
        for message in self._mirrored(events):
            self.controller.conversation.append_message(message)
        await self._show_claimed(events)
        for event in events:
            if event.slip is not None:
                self._record_slip(event.slip)

    async def _ask_harness_to_stop(self) -> None:
        try:
            await self.interrupt_turn()
        except Exception as exc:
            logger.warning(
                "interrupt_turn() failed", creature=self.config.name, error=str(exc)
            )
