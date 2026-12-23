"""Single event consumer + batch-turn driver (queue-first event system).

Single-consumer event batching and serialized turn execution for agents.

Each inbox claim is segmented into maximal stackable runs, with one turn driven
per run. The processing lock allows shutdown to join an in-flight turn.
"""

import asyncio
from typing import Any

from kohakuterrarium.core.agent.restore_hold import RestoreHold
from kohakuterrarium.core.agent.turn.inbound import (
    inbound_metadata,
    is_inbound,
    record_inbound,
)
from kohakuterrarium.core.agent.turn.mid_turn import _to_serializable_content
from kohakuterrarium.core.agent.turn.startup_output import StartupOutput, output_turn
from kohakuterrarium.core.controller.context import declare_message_origin
from kohakuterrarium.core.agent.tools.runtime_tools import _make_job_label
from kohakuterrarium.core.event_inbox import EventEnvelope, EventInbox, TurnOutcome
from kohakuterrarium.core.events import TriggerEvent, message_source
from kohakuterrarium.core.metrics_hook import metrics
from kohakuterrarium.core.pending_input import pending_id_of
from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.core.trigger_manager import TriggerManager
from kohakuterrarium.errors import ResponseStreamError, UnusableResponseError
from kohakuterrarium.session.history.raw import append_user_event_pair
from kohakuterrarium.llm.message import content_parts_to_dicts
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.skills.hints import inject_skill_path_hint
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.work_clock import WaitGroup, counting

logger = get_logger(__name__)

# Fixed cooperative yields coalesce synchronous tool admission with
# promoted tool/sub-agent done callbacks before the inbox claim.
_COALESCE_HOPS = 3


# Notices kept for fired triggers whose events no turn has claimed yet.
MAX_TRIGGER_NOTICES = 256


def _is_fresh_user_input(event) -> bool:
    """A user_input that opens a NEW user turn (not a regen/edit rerun,
    whose branch was pre-incremented by its caller)."""
    ctx = event.context or {}
    return event.type == "user_input" and not ctx.get("rerun")


def segment_stackable(batch: list[EventEnvelope]) -> list[list[EventEnvelope]]:
    """Split a claimed batch into maximal stackable runs.

    An awaited request or non-stackable event (startup / shutdown / error /
    Drive / rerun) becomes its own singleton run and sole primary. A maximal
    span of other stackable events becomes one run folded into one turn.
    Mirrors the controller's break-on-non-stackable batching.
    """
    runs: list[list[EventEnvelope]] = []
    cur: list[EventEnvelope] = []
    for env in batch:
        if env.event.stackable and not env.event.context.get("await_turn"):
            cur.append(env)
        else:
            if cur:
                runs.append(cur)
                cur = []
            runs.append([env])
    if cur:
        runs.append(cur)
    return runs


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
        # Turn mutex — now held ONLY by the single event consumer for the
        # span of a turn so ``stop()`` can join an in-flight turn.
        self._processing_lock = asyncio.Lock()
        self._turn_lock_holder: asyncio.Task | None = None
        # False while a NON-stackable turn (startup / error / Drive) holds
        # the mutex, so nothing folds into it.
        self._active_turn_stackable = True
        self._startup_output = StartupOutput()
        # Live chat reply captures this agent still writes into.
        self._reply_captures: set[ReplyCapture] = set()
        # The single infinite event queue + its one consumer (queue-first
        # event system — see ``core/event_inbox.py`` + this module).
        self._event_inbox = EventInbox()
        self._consumer_task: asyncio.Task | None = None
        # Paused while the running turn waits for a person.
        self._turn_waits = WaitGroup()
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
        # A trigger's drained backlog stashed by ``admit_ready_events`` and
        # flushed onto the inbox right after its primary (UXI-08b).
        self._trigger_backlog_stash: list[TriggerEvent] = []
        # Fired triggers not yet announced: shown when their event is claimed.
        self._trigger_notices: list[tuple[TriggerEvent, str, dict]] = []
        self._bg_dispatch_acks: list[str] = []
        self.trigger_manager = TriggerManager(self._process_event)
        self.trigger_manager.set_host_agent(self)
        # A trigger drains its whole ready backlog on fire and admits the
        # extras here so the burst is absorbed in ONE turn (UXI-08b).
        self.trigger_manager.admit_ready = self.admit_ready_events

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

    def _flush_trigger_backlog_stash(self) -> None:
        """Place a trigger's stashed backlog immediately after its primary.

        The synchronous flush admits no scheduling point, preserving adjacency
        and order in the inbox.
        """
        stash = getattr(self, "_trigger_backlog_stash", None)
        if not stash:
            return
        for event in stash:
            self._event_inbox.put(EventEnvelope(event))
        stash.clear()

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

    def _attach_folded_capture(self, capture: Any) -> None:
        if not isinstance(capture, ReplyCapture):
            return
        self._track_reply_capture(capture)
        capture.mark_queued()
        self._join_active_turn(capture)

    def _attach_claimed_capture(self, capture: Any) -> None:
        if not isinstance(capture, ReplyCapture):
            return
        self._track_reply_capture(capture)
        self._join_active_turn(capture)
        capture.mark_queued(False)

    async def _run_event_consumer(self) -> None:
        """Drain the inbox forever: claim ALL → one turn per stackable run.

        The only park is ``inbox.wait_nonempty()`` (woken by ``put``) plus
        the warm-pause gate; both re-checked each loop so an event landing
        at any boundary is never lost and a paused agent processes nothing
        until resume. A ``_consumer_hold`` ("clear the way" for edit /
        regenerate) parks the consumer BEFORE it drains, and re-queues any
        runs already drained into the local batch back to the inbox front
        so the mutation can install its rerun envelope ahead of them."""
        batch: list[EventEnvelope] = []
        try:
            while self._running:
                self._consumer_quiescent.set()
                self._settle_wake.set()
                await self._consumer_resume.wait()
                if not self._running:
                    break
                await self._event_inbox.wait_nonempty()
                if not self._running:
                    break
                # Settle window: yield a small FIXED number of times so
                # simultaneous producers whose event reaches the inbox across
                # several create_task / done-callback hops (bg tool vs
                # sub-agent completion) accumulate, THEN claim them all in one
                # drain → ONE turn. Yielding BEFORE the drain keeps the inbox
                # non-empty throughout (no spurious-empty window). Bounded —
                # never a poll (see ``_COALESCE_HOPS``).
                for _ in range(_COALESCE_HOPS):
                    await asyncio.sleep(0)
                if not self._running:
                    break
                # Paused between the wake and here — re-park (invariant: the
                # queue may hold events while paused; they drain on resume).
                if not self._consumer_resume.is_set():
                    continue
                if self._consumer_hold is not None:
                    self._consumer_quiescent.set()
                    await self._consumer_hold.wait()
                    self._consumer_quiescent.clear()
                    continue
                self._consumer_quiescent.clear()
                batch = self._event_inbox.drain_all()
                for run in segment_stackable(batch):
                    while self._running:
                        await self._consumer_resume.wait()
                        if not self._running or not self._consumer_resume.is_set():
                            continue
                        workspace = getattr(self, "workspace", None)
                        boundary = getattr(workspace, "move_boundary", None)
                        if boundary is None:
                            break
                        await boundary()
                        if (
                            self._consumer_resume.is_set()
                            and workspace.move_boundary is boundary
                        ):
                            break
                    if not self._running:
                        self._reject_run(run, status="rejected")
                        continue
                    if self._consumer_hold is not None:
                        remaining = self._requeue_in_front(batch, run)
                        batch = remaining
                        break
                    try:
                        with counting(self._turn_waits):
                            await self._run_turn_for_batch(run)
                    except asyncio.CancelledError:
                        self._reject_run(run, status="interrupted")
                        raise
                    except Exception as e:
                        logger.error("Turn crashed in event consumer", exc_info=True)
                        self._record_rerun_execution_error(run[0].event, e)
                        self._reject_run(run, status="error")
        except asyncio.CancelledError:
            pass
        finally:
            self._reject_run(batch)
            self._drain_and_reject_inbox()
            self._settle_wake.set()

    def _requeue_in_front(
        self, batch: list[EventEnvelope], run: list[EventEnvelope]
    ) -> list[EventEnvelope]:
        """Return ``run`` and everything after it to the inbox front, order kept.

        The consumer must never park on the hold while still holding drained
        envelopes: a rerun envelope installed at the front while it parks
        must run before every re-queued run."""
        start = len(batch)
        if run:
            first = run[0]
            for i, env in enumerate(batch):
                if env is first:
                    start = i
                    break
        self._event_inbox.put_front(batch[start:])
        return []

    async def _run_turn_for_batch(self, run: list[EventEnvelope]) -> None:
        """Run ONE turn for a stackable run and resolve its futures.

        Captures (``run`` / ``run_stream`` / ``run_event`` / a chat reply)
        attach BEFORE the turn so they record it from the start and detach after.
        The turn mutex is held for the whole turn so ``stop()`` can join."""
        run = [env for env in run if not env.withdrawn]
        if not run:
            return
        events = [env.event for env in run]
        primary = events[0]
        captures = [env.capture for env in run if env.capture is not None]
        completion = asyncio.get_running_loop().create_future()
        self._turn_completion = completion
        self._active_event_run = run
        self._active_event_captures = captures
        interrupted = False
        attached = False
        try:
            if getattr(self, "_interrupt_finalizers", ()):
                wakeup = self._interrupt_fence_wakeup
                while not self._interrupt_finalizer_error:
                    interrupted_by_user = bool(
                        primary.context.get("interrupted_by_user")
                    )
                    if interrupted_by_user or any(env.withdrawn for env in run):
                        for capture in captures:
                            self._close_reply_capture(capture)
                        self._resolve_run(
                            run, status="interrupted", interrupted=interrupted_by_user
                        )
                        return
                    if not self._interrupt_finalizers:
                        break
                    wakeup.clear()
                    await wakeup.wait()
            error = getattr(self, "_interrupt_finalizer_error", None)
            if error:
                reason = f"Interrupted job settlement failed: {error}"
                for env in run:
                    if env.future is not None and env.event.type == "user_input":
                        env.event.context["settlement_error"] = reason
                raise RuntimeError(reason)
            for cap in captures:
                if isinstance(cap, ReplyCapture):
                    self._track_reply_capture(cap)
                    cap.attach_turn()
                    cap.mark_queued(False)
                self.output_router.add_secondary(cap)
            attached = True
            async with self._processing_lock:
                self._turn_lock_holder = asyncio.current_task()
                self._active_turn_stackable = primary.stackable
                try:
                    if not self._running:
                        self._reject_run(run, status="rejected")
                        return
                    self._startup_output.begin_turn(run)
                    await self._begin_batch(events)
                    await self._process_batch_with_controller(events, self.controller)
                    interrupted = bool(
                        primary.context.get("interrupted_by_user")
                    ) or any(env.withdrawn for env in run)
                finally:
                    self._startup_output.end_turn()
                    self._turn_lock_holder = None
                    self._active_turn_stackable = True
                if interrupted:
                    self._flush_trigger_backlog_stash()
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
            if self._turn_completion is completion:
                self._turn_completion = None
            if not completion.done():
                completion.set_result(None)
        self._resolve_run(
            run,
            status="interrupted" if interrupted else "ok",
            interrupted=bool(primary.context.get("interrupted_by_user")),
        )

    def _resolve_run(
        self, run: list[EventEnvelope], *, status: str, interrupted: bool = False
    ) -> None:
        """Resolve every awaiting envelope's future at turn end.

        The first envelope of a fresh run is the primary (``was_primary``);
        the rest folded. Capture-based callers build their ``TurnResult``
        from their own capture and read only ``status`` + interrupt here."""
        for idx, env in enumerate(run):
            fut = env.future
            if fut is None or fut.done():
                continue
            fut.set_result(
                TurnOutcome(
                    status=status,
                    was_primary=(idx == 0),
                    interrupted_by_user=interrupted,
                )
            )

    def _reject_run(
        self, run: list[EventEnvelope], *, status: str = "rejected"
    ) -> None:
        """Resolve a run's futures as non-primary rejection (stop / crash)."""
        for env in run:
            fut = env.future
            if fut is not None and not fut.done():
                fut.set_result(TurnOutcome(status=status, was_primary=False))
            self._close_reply_capture(env.capture)

    def _drain_and_reject_inbox(self) -> None:
        """On consumer exit, reject every leftover awaiting future so no
        ``run`` / ``run_event`` caller hangs after the agent stopped."""
        for env in self._event_inbox.drain_all():
            fut = env.future
            if fut is not None and not fut.done():
                fut.set_result(TurnOutcome(status="rejected", was_primary=False))
        self._close_all_reply_captures()

    async def _begin_batch(self, events: list) -> None:
        """Pre-turn side effects for the whole batch: primary branch /
        session / output / plugin bookkeeping, folded-event injected
        records, and ONE combined background-delivery banner."""
        primary = events[0]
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
                await self._record_primary_user_input(opener)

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
            await self.output_router.emit(
                OutputEvent(type="user_input", content=content, payload=payload)
            )

        if self.plugins is not None:
            await self.plugins.notify("on_event", event=primary)
        if primary.type == "user_input" or any(
            _is_fresh_user_input(event) for event in events
        ):
            inject_skill_path_hint(self)

        # Folded events get their own injected record + queued-banner-clear
        # frame (only user-facing kinds — background completions get the
        # combined delivery banner below instead).
        for evt in events:
            if evt is not primary and evt.type in ("user_input", "trigger"):
                await self._record_folded_user_event(evt, opens_turn=evt is opener)
            elif is_inbound(evt):
                await record_inbound(self, evt)

        self._announce_claimed_triggers(events)
        self._emit_batch_background_banner(events)

    def _stage_trigger_notice(
        self, event: TriggerEvent, detail: str, metadata: dict
    ) -> None:
        """Hold a fired trigger's notice until a turn claims its event."""
        self._trigger_notices.append((event, detail, metadata))
        del self._trigger_notices[:-MAX_TRIGGER_NOTICES]

    def _announce_claimed_triggers(self, events: list) -> None:
        """Emit ``trigger_fired`` for each claimed event a trigger produced."""
        if not self._trigger_notices:
            return
        claimed = {id(event) for event in events}
        waiting = []
        for notice in self._trigger_notices:
            event, detail, metadata = notice
            if id(event) in claimed:
                self.output_router.notify_activity(
                    "trigger_fired", detail, metadata=metadata
                )
            else:
                waiting.append(notice)
        self._trigger_notices = waiting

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
        await self.session_store.run(
            append_user_event_pair,
            self.session_store,
            self.config.name,
            dict(payload),
            self._turn_index,
            self._branch_id,
            ppath,
        )

    async def _record_folded_user_event(self, evt, *, opens_turn: bool = False) -> None:
        """Record + notify one folded user_input/trigger event so the FE
        pops its queued banner and replay shows it as its own bubble.

        ``opens_turn``: the event is the turn opener, already recorded as the
        turn's ``user_input`` pair, so only the frame is sent.
        """
        content = _to_serializable_content(self._resolve_injected_content(evt))
        pending_id = pending_id_of(evt)
        if not opens_turn:
            await self._record_injected_input_event(
                content, pending_id=pending_id, source=message_source(evt)
            )
        metadata = {
            "content": content,
            "turn_index": self._turn_index,
            "branch_id": self._branch_id,
        }
        if pending_id:
            metadata["pending_id"] = pending_id
        self.output_router.notify_activity(
            "user_input_injected",
            "",
            metadata=metadata,
        )
        await asyncio.sleep(0)

    def _emit_batch_background_banner(self, events: list) -> None:
        """Emit ONE ``background_result`` activity for every background
        completion in the batch — ``delivered: a, b, c`` instead of one
        banner per completion. Carries per-event metadata in ``jobs`` and
        keeps singular ``label`` / ``job_id`` for un-updated renderers."""
        jobs: list[dict] = []
        labels: list[str] = []
        kinds: set[str] = set()
        for evt in events:
            if evt.type not in ("tool_complete", "subagent_output"):
                continue
            job_id = getattr(evt, "job_id", "") or ""
            if not job_id:
                continue
            kind = (
                "subagent"
                if evt.type == "subagent_output" or job_id.startswith("agent_")
                else "tool"
            )
            _, label = _make_job_label(job_id)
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
        pure_feedback = bool(events) and all(
            getattr(evt, "type", None) == "tool_complete" for evt in events
        )
        carries_results = any(
            getattr(evt, "type", None) in {"tool_complete", "subagent_output"}
            for evt in events
        )
        return {
            "turn_index": turn_index,
            "branch_id": branch_id,
            "origin_known": pure_feedback or not carries_results,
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

    async def _process_batch_with_controller(self, events: list, controller) -> None:
        """Push the whole stackable run to the controller (one combined
        ``role=user`` message) and drive the controller loop. Cancellable
        via ``interrupt()``."""
        primary = events[0]
        self._clear_rerun_execution_error(primary)
        self._bind_deferred_model()
        self._prepare_processing_cycle(primary, controller)
        # The controller turns this batch into one user message; declare the
        # branch it is written on so a later compaction can attribute its text.
        declare_message_origin(controller, self._message_origin(events))
        self._note_turn_events(events)
        for event in events:
            await controller.push_event(event)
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
        all_round_text: list[str] = []
        loop_task = asyncio.create_task(
            self._run_controller_loop(controller, all_round_text)
        )
        self._processing_task = loop_task
        response_stream_failed = False
        try:
            await loop_task
        except asyncio.CancelledError:
            logger.info("Processing cancelled by interrupt")
            self.output_router.notify_activity(
                "interrupt", "[system] Processing interrupted"
            )
        except Exception as e:
            error_type = type(e).__name__
            error_msg = str(e)
            self._record_rerun_execution_error(primary, e)
            logger.error("Processing error", error_type=error_type, error=error_msg)
            error_metadata = {"error_type": error_type, "error": error_msg}
            if isinstance(e, (ResponseStreamError, UnusableResponseError)):
                response_stream_failed = True
                error_metadata["response_outcome"] = e.response_outcome
            self.output_router.notify_activity(
                "processing_error",
                f"[{error_type}] {error_msg}",
                metadata=error_metadata,
            )
            metrics.observe_error("controller")
        finally:
            self._release_direct_collectors(settle_uncollected=response_stream_failed)
            self._processing_task = None
        if response_stream_failed and self._interrupt_finalizers:
            # Settle direct results before the turn snapshot. The wait is
            # cancellable independently of the finalizers that own the jobs.
            self._processing_task = asyncio.create_task(
                asyncio.wait(tuple(self._interrupt_finalizers))
            )
            try:
                await self._processing_task
            except asyncio.CancelledError:
                self.output_router.notify_activity(
                    "interrupt", "[system] Processing interrupted"
                )
            finally:
                self._processing_task = None
        if self._interrupt_requested and not any(
            env.withdrawn for env in getattr(self, "_active_event_run", None) or []
        ):
            primary.context["interrupted_by_user"] = True
        if self._turn_stopped:
            primary.context["turn_stopped"] = self._turn_stopped
        await self._finalize_processing(
            primary,
            controller,
            all_round_text,
            publish_content=not response_stream_failed,
        )
