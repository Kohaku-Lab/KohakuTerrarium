"""The single event consumer and the driver of one turn.

A turn claims from the inbox what it opens with; the rest stays queued for the
round boundaries of that turn (``turn/mid_turn.py``) or for a later one. The
processing lock allows shutdown to join an in-flight turn.
"""

import asyncio
from typing import Any

from kohakuterrarium.core.recovery.missing_folder import tell_folder_gone
from kohakuterrarium.core.agent.restore_hold import RestoreHold
from kohakuterrarium.core.agent.turn.crossed import tell_crossed
from kohakuterrarium.core.agent.turn.inbound import (
    inbound_metadata,
)
from kohakuterrarium.core.agent.turn.later import ReadsLater, takes_later_along
from kohakuterrarium.core.agent.turn.mid_turn import _to_serializable_content
from kohakuterrarium.core.agent.turn.output_wiring import TurnEnding
from kohakuterrarium.core.given.files import keep_waiting_given
from kohakuterrarium.core.incoming.startup_output import StartupOutput, output_turn
from kohakuterrarium.core.asyncio_compat import cancellation_requested
from kohakuterrarium.core.controller.command_answers import CommandAnswers
from kohakuterrarium.core.controller.context import declare_message_origin
from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.core.incoming.inbox import (
    EventEnvelope,
    EventInbox,
    keeps_own_turn,
)
from kohakuterrarium.core.events import EventType, TriggerEvent, message_source
from kohakuterrarium.core.metrics_hook import metrics
from kohakuterrarium.core.recovery.outage import OutageDesk
from kohakuterrarium.core.incoming.pending import pending_id_of
from kohakuterrarium.core.recovery.silence import SilenceDesk
from kohakuterrarium.core.spoken import SpokenText
from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.core.trigger_manager import TriggerManager
from kohakuterrarium.core.incoming.ways import way_said
from kohakuterrarium.errors import ResponseStreamError, UnusableResponseError
from kohakuterrarium.session.history.raw import append_user_event_pair
from kohakuterrarium.llm.message import content_parts_to_dicts
from kohakuterrarium.llm.recovery.outage import passing_fault
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.router.turn import OUTAGE_ACTIVITY, SILENCE_ACTIVITY
from kohakuterrarium.skills.hints import inject_skill_path_hint
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.carried import fault_text
from kohakuterrarium.utils.timing.work_clock import WaitGroup, counting

refusal_of = deferred("kohakuterrarium.llm.recovery.refusal:refusal_of")
logger = get_logger(__name__)

# Fixed cooperative yields coalesce synchronous tool admission with
# promoted tool/sub-agent done callbacks before the inbox claim.
_COALESCE_HOPS = 3


def _is_fresh_user_input(event) -> bool:
    """A user_input that opens a NEW user turn (not a regen/edit rerun,
    whose branch was pre-incremented by its caller)."""
    ctx = event.context or {}
    return event.type == "user_input" and not ctx.get("rerun")


class AgentEventLoopMixin:
    """The single consumer + batch-turn driver mixed into ``Agent``."""

    def _init_event_state(self) -> None:
        self._running = False
        # Warm-pause admission gate (UXI-11): when True, new turns are
        # buffered instead of run; the runtime stays live.
        self._paused = False
        self._shutdown_event = asyncio.Event()
        # Set once the startup trigger's awaited turn has settled inside
        # ``_drive_input`` (or immediately when no startup trigger is
        # configured). The Terrarium restoration barrier waits on this so
        # Drive reconciliation never runs against an un-settled creature.
        self._startup_settled = asyncio.Event()
        # The input's ``get_input()`` call that is being waited for.
        self._input_read: Any = None
        # Turn mutex — now held ONLY by the single event consumer for the
        # span of a turn so ``stop()`` can join an in-flight turn.
        self._processing_lock = asyncio.Lock()
        self._turn_lock_holder: asyncio.Task | None = None
        # False during the startup turn, which no event joins.
        self._active_turn_open = True
        # The envelope number of the rerun that opened the running turn, or 0.
        self._rerun_number = 0
        # Whether the controller has the events of the running turn.
        self._events_told = False
        self._startup_output = StartupOutput()
        # Live chat reply captures this agent still writes into.
        self._reply_captures: set[ReplyCapture] = set()
        self._bg_dispatch_acks: dict[str, str] = {}
        self._command_answers = CommandAnswers()
        # The single infinite event queue + its one consumer (queue-first
        # event system — see ``core/incoming/inbox.py`` + this module).
        self._event_inbox = EventInbox()
        self.reads_later = ReadsLater(self._event_inbox, lambda: bool(self._running))
        self._consumer_task: asyncio.Task | None = None
        # Paused while the running turn waits for a person.
        self._turn_waits = WaitGroup()
        self.outage = OutageDesk(self.config.outage, self._tell_outage)
        self.silence = SilenceDesk(self._tell_silence, lambda: self.outage.clock)
        # Warm-pause gate for the consumer: set = draining, cleared = paused.
        self._consumer_resume = asyncio.Event()
        self._consumer_resume.set()
        # Set while the agent starts before its saved session is attached.
        self._restore_hold: RestoreHold | None = None
        # "Clear the way" hold for edit / regenerate: while set, the consumer
        # parks before draining so a history mutation can install its rerun
        # envelope at the inbox front. ``_consumer_quiescent`` is set while the
        # consumer is parked at the top of the loop with nothing drained in
        # hand — the signal a clear flow awaits before enqueueing its rerun.
        self._consumer_hold: asyncio.Event | None = None
        # Held while an input makes another branch the live one; later inputs
        # with a branch of their own wait here.
        self._branch_send_lock = asyncio.Lock()
        self._consumer_quiescent = asyncio.Event()
        # Set when the consumer parks or ends and when awaited work changes.
        self._settle_wake = asyncio.Event()
        self.trigger_manager = TriggerManager(
            self._process_event,
            post_event=self.post_event,
            running_turn=lambda: getattr(self, "_turn_completion", None),
        )
        self.trigger_manager.set_host_agent(self)
        self._init_waiting_state()

    @property
    def turn_input_ids(self) -> tuple[str, ...]:
        """Pending ids of the fresh user inputs the running turn has claimed.

        Oldest first; an input folded mid-turn is listed from the moment it
        is claimed, even if it turns out empty. Withdrawn envelopes, reruns
        and inputs without a string id are left out. ``()`` when no turn is
        running."""
        ids = (
            pending_id_of(env.event)
            for env in getattr(self, "_active_event_run", None) or []
            if not env.withdrawn and _is_fresh_user_input(env.event)
        )
        return tuple(pid for pid in ids if isinstance(pid, str) and pid)

    def _track_reply_capture(self, capture: Any) -> None:
        registry = getattr(self, "_reply_captures", None)
        if isinstance(capture, ReplyCapture) and registry is not None:
            registry.add(capture)

    def _close_reply_capture(self, capture: Any) -> None:
        if isinstance(capture, ReplyCapture):
            capture.close()
            registry = getattr(self, "_reply_captures", None)
            if registry is not None:
                registry.discard(capture)

    def _close_all_reply_captures(self) -> None:
        registry = getattr(self, "_reply_captures", None)
        for capture in list(registry or ()):
            capture.close()
        if registry is not None:
            registry.clear()

    def _join_active_turn(self, capture: ReplyCapture) -> None:
        active = getattr(self, "_active_event_captures", None)
        if active is None or capture in active:
            return
        capture.attach_turn()
        active.append(capture)
        self.output_router.add_secondary(capture)

    def _attach_folded_capture(self, capture: Any, *, joins: bool = True) -> None:
        if not isinstance(capture, ReplyCapture):
            return
        self._track_reply_capture(capture)
        capture.mark_queued()
        if joins:
            self._join_active_turn(capture)

    def _attach_claimed_capture(self, capture: Any) -> None:
        if not isinstance(capture, ReplyCapture):
            return
        self._track_reply_capture(capture)
        self._join_active_turn(capture)
        capture.mark_queued(False)

    async def _run_event_consumer(self) -> None:
        """Run turns until the agent stops, each opened by one claim.

        A turn claims only what it opens with; everything else stays in the
        inbox, where the round boundaries of that turn can take it. The consumer
        parks while the inbox is empty, turns are paused, a workspace move waits
        for the agent, or ``_consumer_hold`` keeps the way clear for an edit."""
        passed_boundary = None
        turn_ended = False
        try:
            while self._running:
                self._consumer_quiescent.set()
                self._settle_wake.set()
                await self._consumer_resume.wait()
                if not self._running:
                    break
                # What waited for the last turn to end starts without a gap.
                follows = turn_ended and self._event_inbox.opens_own_turn()
                turn_ended = False
                await self._event_inbox.wait_nonempty()
                # Completions of one moment reach the inbox over several
                # scheduling hops; a fixed number of yields lets them share a turn.
                for _ in range(0 if follows else _COALESCE_HOPS):
                    await asyncio.sleep(0)
                await self._keep_waiting_given()
                if not self._running:
                    break
                if not self._consumer_resume.is_set():
                    continue
                if self._consumer_hold is not None:
                    await self._consumer_hold.wait()
                    continue
                workspace = getattr(self, "workspace", None)
                boundary = getattr(workspace, "move_boundary", None)
                if boundary is not None and boundary is not passed_boundary:
                    self._schedule_waiting()
                    await boundary()
                    passed_boundary = boundary
                    continue
                passed_boundary = None
                self._consumer_quiescent.clear()
                run = self._event_inbox.claim_run()
                if not run:
                    continue
                try:
                    with counting(self._turn_waits):
                        await self._run_turn_for_batch(run)
                except asyncio.CancelledError:
                    self._reject_run(run, status="interrupted")
                    raise
                except Exception as e:
                    logger.error("Turn crashed in event consumer", exc_info=True)
                    self._record_rerun_execution_error(run[0].event, e)
                    self._resolve_run(run, status="error")
                    self._reject_run(run, status="error")
                turn_ended = True
        except asyncio.CancelledError:
            pass
        finally:
            self._drain_and_reject_inbox()
            self._settle_wake.set()

    def _tell_outage(self, told: dict[str, Any] | None) -> None:
        """Show that the creature waits for a model's service, or no longer does."""
        self.output_router.notify_activity(OUTAGE_ACTIVITY, "", {"outage": told})

    def _tell_silence(self, told: list[dict[str, Any]]) -> None:
        """Show which requests a model's service has taken and not begun to answer."""
        self.output_router.notify_activity(SILENCE_ACTIVITY, "", {"silence": told})

    async def _keep_waiting_given(self) -> None:
        await keep_waiting_given(self._event_inbox, self.session_store)

    async def _run_turn_for_batch(self, run: list[EventEnvelope]) -> None:
        """Run ONE turn for a stackable run and resolve its futures.

        Captures (``run`` / ``run_stream`` / ``run_event`` / a chat reply)
        attach BEFORE the turn so they record it from the start and detach after.
        The turn mutex is held for the whole turn so ``stop()`` can join."""
        primary = run[0].event
        captures = [env.capture for env in run if env.capture is not None]
        completion = asyncio.get_running_loop().create_future()
        self._turn_completion = completion
        self._active_event_run = run
        self._active_event_captures = captures
        ending = TurnEnding()
        attached = False
        try:
            self._prepare_processing_cycle(primary)
            while self._interrupt_finalizers:
                if any(env.withdrawn for env in run):
                    self._reject_run(run, status="interrupted")
                    await self._tell_rest()
                    return
                self._interrupt_fence_wakeup.clear()
                await self._interrupt_fence_wakeup.wait()
            for cap in captures:
                if isinstance(cap, ReplyCapture):
                    self._track_reply_capture(cap)
                    cap.attach_turn()
                    cap.mark_queued(False)
                self.output_router.add_secondary(cap)
            attached = True
            async with self._processing_lock:
                self._turn_lock_holder = asyncio.current_task()
                self._active_turn_open = primary.type != EventType.STARTUP
                self._rerun_number = (
                    run[0].number if primary.context.get("rerun") else 0
                )
                self._events_told = False
                if self._active_turn_open:
                    self.reads_later.turn_began()
                try:
                    if not self._running:
                        self._reject_run(run, status="rejected")
                        return
                    self._startup_output.begin_turn(run)
                    ending = await self._run_turn(run)
                finally:
                    self._startup_output.end_turn()
                    self._turn_lock_holder = None
                    self._active_turn_open = True
                    self._rerun_number = 0
        finally:
            if attached:
                for cap in list(captures):
                    self.output_router.remove_secondary(cap)
                for cap in list(captures):
                    if isinstance(cap, ReplyCapture):
                        cap.detach_turn()
                        if cap.closed:
                            registry = getattr(self, "_reply_captures", None)
                            if registry is not None:
                                registry.discard(cap)
            self._active_event_run = None
            self._active_event_captures = None
            self._keep_mail()
            if self._turn_completion is completion:
                self._turn_completion = None
            if not completion.done():
                completion.set_result(None)
        # A turn ends the same way for a stop and for the end of its consumer.
        if cancellation_requested(asyncio.current_task()):
            raise asyncio.CancelledError
        self._resolve_run(
            run,
            status="interrupted" if ending.stopped else "ok",
            interrupted=bool(primary.context.get("interrupted_by_user")),
            stopped="" if self.ended_itself else self._turn_stopped,
        )

    async def _run_turn(self, run: list[EventEnvelope]) -> TurnEnding:
        """Open the turn of ``run``, run its rounds and end it.

        A fault outside the rounds is raised once everybody has heard of the end."""
        primary = run[0].event
        joins = not (run[0].alone or keeps_own_turn(primary))
        fault = None
        try:
            if joins:
                self._join_claimed(self._claim_foldable())
            elif takes_later_along(run[0]):
                self._join_claimed(self._claim_later())
            events = [env.event for env in run]
            begun = len(events)
            await self._begin_batch(events)
            if joins:
                await self._take_late_arrivals(events)
            self._open_requests(events, begun)
            ending = await self._process_batch_with_controller(events, self.controller)
        except Exception as exc:
            fault = exc
            ending = await self._break_off(run, exc)
        try:
            await self._finalize_processing(primary, ending)
        except Exception as exc:
            if fault is None:
                fault = exc
                self._tell_fault(exc)
        if fault is not None:
            raise fault
        return ending

    async def _break_off(self, run: list[EventEnvelope], exc: Exception) -> TurnEnding:
        """Keep the events of a turn that broke outside its rounds, and say why."""
        try:
            if not self._events_told:
                for env in run:
                    await self.controller.push_event(env.event)
            await self._keep_unread(self.controller)
        except Exception:
            logger.error("Events of a broken turn not kept", exc_info=True)
        return TurnEnding(publish_content=False, failure=self._tell_fault(exc))

    def _tell_fault(self, exc: Exception) -> str:
        """Show ``exc`` as what broke the turn; its text for those who wait."""
        error_type, error = type(exc).__name__, fault_text(exc)
        self.output_router.notify_activity(
            "processing_error",
            f"[{error_type}] {error}",
            metadata={"error_type": error_type, "error": error},
        )
        return f"{error_type}: {error}"

    async def _keep_unread(self, controller) -> None:
        """Put what the turn took and no request carried into the conversation."""
        run = getattr(self, "_active_event_run", None) or []
        withdrawn = frozenset(id(env.event) for env in run if env.withdrawn)
        await controller.take_left_events(withdrawn)

    async def _take_late_arrivals(self, events: list[TriggerEvent]) -> None:
        """Add what arrived while the turn was opening to its first model call."""
        await self._keep_waiting_given()
        while claimed := self._claim_foldable():
            self._join_claimed(claimed)
            late = [env.event for env in claimed]
            events.extend(late)
            await self._show_claimed(late)
            await self._keep_waiting_given()

    def _resolve_run(
        self,
        run: list[EventEnvelope],
        *,
        status: str,
        interrupted: bool = False,
        stopped: str = "",
    ) -> None:
        """Resolve every awaiting envelope's future at turn end.

        The first envelope of a fresh run is the primary (``was_primary``);
        the rest folded. Capture-based callers build their ``TurnResult``
        from their own capture and read only ``status``, interrupt and stop here."""
        for idx, env in enumerate(run):
            env.resolve(
                status,
                was_primary=idx == 0,
                interrupted_by_user=interrupted,
                stopped=stopped,
            )

    def _reject_run(
        self, run: list[EventEnvelope], *, status: str = "rejected"
    ) -> None:
        """Resolve a run's futures as non-primary rejection (stop / crash)."""
        for env in run:
            env.resolve(status)
            self._close_reply_capture(env.capture)

    def _drain_and_reject_inbox(self) -> None:
        """On consumer exit, reject every leftover awaiting future so no
        ``run`` / ``run_event`` caller hangs after the agent stopped."""
        for env in self._event_inbox.drain_all():
            env.resolve("rejected")
        # What was set aside is read after the next start; nobody waits for that.
        for env in self._event_inbox.aside:
            env.resolve("rejected")
        self._close_all_reply_captures()

    async def _begin_batch(self, events: list) -> None:
        """Pre-turn side effects for the whole batch: primary branch /
        session / output / plugin bookkeeping, folded-event injected
        records, and ONE combined background-delivery banner."""
        primary = events[0]
        tell_crossed(self, events)
        is_rerun = bool(primary.context.get("rerun")) if primary.context else False
        is_edited = bool(primary.context.get("edited")) if primary.context else False
        is_pure_rerun = is_rerun and not is_edited

        # A fresh (non-rerun) user_input introduces a NEW user turn — advance
        # even when it is FOLDED behind a non-user primary (e.g. a background
        # completion claimed in the same batch), so the folded message is
        # stamped under the new (turn_index, branch_id), not the previous
        # turn's stale ids. A rerun primary keeps its pre-incremented branch.
        # The first fresh user_input opens the turn even when folded behind a
        # non-user primary, so the branch tree records the turn it advanced to.
        opener = (
            None
            if is_rerun
            else next((e for e in events if _is_fresh_user_input(e)), None)
        )
        if opener is not None:
            self._advance_turn_for_user_input()
            if self.session_store is not None:
                try:
                    await self._record_primary_user_input(opener)
                except Exception as exc:
                    # The creature answers all the same, and the user hears of it.
                    logger.warning(
                        "User input not recorded", error=str(exc), exc_info=True
                    )
                    if self._session_output is not None:
                        self._session_output.not_saved(exc)
            await tell_folder_gone(self)

        if (
            primary.type == "user_input"
            and self.output_router is not None
            and not is_pure_rerun
        ):
            content = _to_serializable_content(primary.content)
            payload = {"turn_index": self._turn_index, "branch_id": self._branch_id}
            if pending_id := pending_id_of(primary):
                payload["pending_id"] = pending_id
            if request_id := primary.context.get("request_id"):
                payload["request_id"] = request_id
            if way := way_said(primary):
                payload["way"] = way
            await self.output_router.emit(
                OutputEvent(type="user_input", content=content, payload=payload)
            )

        if self.plugins is not None:
            await self.plugins.notify("on_event", event=primary)
        if primary.type == "user_input" or any(
            _is_fresh_user_input(event) for event in events
        ):
            inject_skill_path_hint(self)

        await self._show_claimed(events, primary=primary, opener=opener)

    def _advance_turn_for_user_input(self) -> None:
        """Bump turn_index + allocate a collision-safe branch_id for a fresh
        user turn (was inline in ``_process_event``)."""
        if self._turn_index > 0 and self._branch_id > 0:
            self._parent_branch_path = list(self._parent_branch_path)
            self._parent_branch_path.append((self._turn_index, self._branch_id))
        self._turn_index += 1
        helper = getattr(self, "_max_branch_id_for_turn", None)
        existing_max = helper(self._turn_index) if helper else 0
        self._branch_id = existing_max + 1 if existing_max > 0 else 1

    async def _record_primary_user_input(self, event) -> None:
        """Append the ``user_input`` + ``user_message`` session events for a
        fresh (non-rerun) user turn."""
        content = (
            content_parts_to_dicts(event.content)
            if hasattr(event, "is_multimodal") and event.is_multimodal()
            else (event.content or "")
        )
        ppath = [tuple(p) for p in self._parent_branch_path]
        payload = {"content": content}
        pending_id = pending_id_of(event)
        if pending_id:
            payload["pending_id"] = pending_id
        if source := message_source(event):
            payload["source"] = source
        if way := way_said(event):
            payload["way"] = way
        await self.session_store.run(
            append_user_event_pair,
            self.session_store,
            self.config.name,
            dict(payload),
            self._turn_index,
            self._branch_id,
            ppath,
        )

    def _emit_batch_background_banner(self, events: list) -> None:
        """Emit ONE ``background_result`` activity for every background
        completion in the batch — ``delivered: a, b, c`` instead of one
        banner per completion. Carries per-event metadata in ``jobs`` and
        keeps singular ``label`` / ``job_id`` for un-updated renderers."""
        jobs: list[dict] = []
        labels: list[str] = []
        kinds: set[str] = set()
        for evt in events:
            if evt.type != EventType.TOOL_COMPLETE:
                continue
            job_id = getattr(evt, "job_id", "") or ""
            if not job_id:
                continue
            kind = "subagent" if job_id.startswith("agent_") else "tool"
            _, label = make_job_label(job_id)
            jobs.append({"job_id": job_id, "kind": kind, "label": label})
            labels.append(label)
            kinds.add(kind)
        if not jobs:
            return
        turn_index, branch_id, _ = output_turn(self)
        kind = next(iter(kinds)) if len(kinds) == 1 else "mixed"
        noun = "result" if len(labels) == 1 else "results"
        self.output_router.notify_activity(
            "background_result",
            f"background {noun} delivered: " + ", ".join(labels),
            metadata={
                "labels": labels,
                "jobs": jobs,
                "kind": kind,
                "count": len(labels),
                "label": labels[0] if len(labels) == 1 else ", ".join(labels),
                "job_id": jobs[0]["job_id"],
                "turn_index": turn_index,
                "branch_id": branch_id,
            },
        )

    def _notify_drive_turn(self, event) -> None:
        """Mark a turn that a Drive delivery started, for every output surface."""
        ctx = event.context or {}
        projected = ctx.get("drive") if isinstance(ctx.get("drive"), dict) else {}
        drive_id = str(ctx.get("drive_id") or "")
        kind = str(ctx.get("drive_kind") or projected.get("kind") or "drive")
        reason = str(ctx.get("delivery_reason") or event.type.removeprefix("drive_"))
        objective = str(projected.get("objective") or "")[:240]
        detail = f"[drive] {kind} {drive_id} ({reason})"
        if objective:
            detail += f": {objective}"
        self.output_router.notify_activity(
            "drive_turn",
            detail,
            metadata={
                "drive_id": drive_id,
                "drive_kind": kind,
                "delivery_reason": reason,
                "delivery_id": str(ctx.get("delivery_id") or ""),
                "objective": objective,
                "event_type": event.type,
                "turn_index": self._turn_index,
                "branch_id": self._branch_id,
            },
        )

    def _message_origin(self, events: list) -> dict[str, Any]:
        """Branch provenance for the user message this batch produces.

        A batch that mixes real user input with job results merges both into
        one message without naming the jobs, so nothing proves which turns it
        came from and it is marked unknown. A pure feedback round does name
        them (``job_ids``), which is resolvable downstream.
        """
        turn_index, branch_id, _ = output_turn(self)
        if not isinstance(turn_index, int) or not isinstance(branch_id, int):
            return {}
        kinds = {event.type == EventType.TOOL_COMPLETE for event in events}
        return {
            "turn_index": turn_index,
            "branch_id": branch_id,
            "origin_known": len(kinds) < 2,
            **inbound_metadata(events),
        }

    def _clear_rerun_execution_error(self, event) -> None:
        """Drop a prior accepted-rerun error once a new rerun starts executing."""
        if event.context.get("rerun"):
            self._branch_execution_error = None

    def _record_rerun_execution_error(self, event, exc: BaseException) -> None:
        """Bind an accepted rerun's failure to the request that opened the branch."""
        if not event.context.get("rerun"):
            return
        self._branch_execution_error = (
            event.context.get("request_id"),
            str(exc),
        )

    async def _process_batch_with_controller(
        self, events: list, controller
    ) -> TurnEnding:
        """Push the whole stackable run to the controller (one combined
        ``role=user`` message) and drive the controller loop. Cancellable
        via ``interrupt()``."""
        primary = events[0]
        self._bind_deferred_model()
        await self._renew_model_access()
        # The controller turns this batch into one user message; declare the
        # branch it is written on so a later compaction can attribute its text.
        declare_message_origin(controller, self._message_origin(events))
        self._note_turn_events(events)
        for event in events:
            await controller.push_event(event)
        self._events_told = True
        await self.output_router.emit(
            OutputEvent(
                type="processing_start",
                payload={"request_id": self._branch_request_id},
            )
        )
        if primary.type.startswith("drive_"):
            self._notify_drive_turn(primary)

        said = SpokenText()
        loop_task = asyncio.create_task(self._run_controller_loop(controller, said))
        self._processing_task = loop_task
        stopped = model_failed = response_stream_failed = False
        failure = ""
        try:
            await loop_task
        except asyncio.CancelledError:
            logger.info("Processing cancelled by interrupt")
            stopped = True
            self._tell_interrupted()
        except Exception as e:
            model_failed = e is controller.model_fault
            error_type = type(e).__name__
            error_msg = str(e)
            self._record_rerun_execution_error(primary, e)
            logger.error("Processing error", error_type=error_type, error=error_msg)
            error_metadata = {"error_type": error_type, "error": error_msg}
            failure = f"{error_type}: {error_msg}"
            if model_failed:
                if passing_fault(e) is not None:
                    error_metadata["passing"] = True
                if (returns_at := self.outage.returns_at(e)) is not None:
                    error_metadata["returns_at"] = returns_at
                if (refusal := refusal_of(e, controller.llm)) is not None:
                    error_metadata["refusal"] = refusal.to_dict()
                    failure = refusal.plain()
            if isinstance(e, (ResponseStreamError, UnusableResponseError)):
                model_failed = response_stream_failed = True
                error_metadata["response_outcome"] = e.response_outcome
            self.output_router.notify_activity(
                "processing_error",
                f"[{error_type}] {error_msg}",
                metadata=error_metadata,
            )
            metrics.observe_error("controller")
        finally:
            if self._interrupt_requested:
                for job_id in list(self._active_handles):
                    self._interrupt_direct_job(job_id)
            self._release_direct_collectors(settle_uncollected=model_failed)
            self._processing_task = None
        await self._keep_unread(controller)
        if model_failed and self._interrupt_finalizers:
            # Settle direct results before the turn snapshot. The wait is
            # cancellable independently of the finalizers that own the jobs.
            self._processing_task = asyncio.create_task(
                asyncio.wait(tuple(self._interrupt_finalizers))
            )
            try:
                await self._processing_task
            except asyncio.CancelledError:
                stopped = True
                self._tell_interrupted()
            finally:
                self._processing_task = None
        if self._turn_stopped:
            primary.context["turn_stopped"] = self._turn_stopped
        return TurnEnding(
            said.text,
            publish_content=not response_stream_failed,
            failure=failure,
            stopped=self._note_stopped(primary, stopped),
        )

    def _note_stopped(self, primary: TriggerEvent, stopped: bool) -> bool:
        """Whether the turn was cut short; ``primary`` keeps that the user did it."""
        if self._interrupt_requested and not any(
            env.withdrawn for env in self._active_event_run or ()
        ):
            primary.context["interrupted_by_user"] = True
        return stopped or self._interrupt_requested
