"""Agent interrupt, per-job cancel and foreground-to-background promotion."""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.core.asyncio_compat import request_cancellation
from kohakuterrarium.core.event_inbox import EventEnvelope, TurnOutcome
from kohakuterrarium.core.pending_input import pending_id_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class AgentInterruptMixin:
    """Stop the active turn, cancel single jobs, promote direct jobs."""

    def _init_interrupt_state(self) -> None:
        # Interrupt: flag + task reference for immediate cancellation
        self._interrupt_requested = False
        # A message the turn makes way for as soon as it is there.
        self._goes_first = ""
        self._processing_task: asyncio.Task | None = None
        self._turn_completion: asyncio.Future[None] | None = None
        # How many events of the active run the model has finished answering.
        self._answered_events = 0
        self._branch_request_id: str | None = None
        self._branch_execution_error: tuple[str | None, str] | None = None

        self._active_handles: dict[str, Any] = {}
        self._interrupt_finalizers: set[asyncio.Task] = set()
        self._interrupt_finalizer_error: str | None = None
        self._interrupt_fence_wakeup = asyncio.Event()
        self._direct_job_meta: dict[str, dict[str, Any]] = {}
        self._bg_controller_notify: dict[str, bool] = {}
        # Turn that spawned each running job — the clear flow cancels jobs
        # whose spawn turn the mutation discards; None = unknown (retained).
        self._job_spawn_turn: dict[str, int | None] = {}
        # Jobs whose completion notifications the clear flow drops.
        self._cleared_job_ids: set[str] = set()
        # Deliverable background jobs (notify=True, non-stateful/-interactive)
        # this turn spawned; the output-wiring guard defers only on these.
        self._turn_dispatched_bg: set[str] = set()

    def interrupt(self, *, send_now: bool | str = False, by_user: bool = True) -> bool:
        """Cancel the active turn; background jobs untouched. False when it goes on.

        ``send_now`` makes way for a message of the user: with it the model is
        told which requests were cut off, so that it returns to them. As the
        pending id of a message it sends that one alone and leaves the others
        waiting; the turn goes on when the message is in it already, and until it
        is there. Without ``send_now`` the conversation says that the user
        stopped, unless not ``by_user``.

        The consumer's turn body swallows the cancellation, finalizes, and
        loops — so any events still queued on the inbox process as the next
        fresh turn (no explicit re-fire needed). Queued Drive deliveries
        are dropped WITHOUT running and settle as user-interrupted, so the
        dispatcher pauses their drive until the user's next turn."""
        self._goes_first = ""
        if isinstance(send_now, str) and send_now:
            if not self._event_inbox.send_first(send_now):
                self._goes_first = send_now
                return False
        self._note_cut_off(bool(send_now))
        active = getattr(self, "_active_event_run", None)
        if active:
            active[0].event.context["interrupted_by_user"] = True
            if by_user and not send_now:
                active[0].event.context["stop_untold"] = True
        self._interrupt_active_turn()
        if self.plugins:
            asyncio.create_task(self.plugins.notify("on_interrupt"))
        dropped = self._event_inbox.remove_where(
            lambda ev: ev.type.startswith("drive_")
        )
        for env in dropped:
            fut = env.future
            if fut is not None and not fut.done():
                fut.set_result(
                    TurnOutcome(
                        status="interrupted",
                        was_primary=False,
                        interrupted_by_user=True,
                    )
                )
        if dropped:
            logger.info(
                "Dropped queued Drive deliveries after user interrupt",
                count=len(dropped),
            )
        logger.info("Agent interrupted", agent_name=self.config.name)
        return True

    def _queue_event(self, envelope: EventEnvelope) -> None:
        """Put an event into the inbox; the turn makes way for one sent now."""
        self._event_inbox.put(envelope)
        if self._goes_first and pending_id_of(envelope.event) == self._goes_first:
            self.interrupt(send_now=self._goes_first)

    def _tell_interrupted(self) -> None:
        """Announce the interrupt; the first time with ``stopped_by`` when the user stopped.

        ``goes_alone`` names the message that opens the next turn by itself.
        """
        active = getattr(self, "_active_event_run", None)
        by_user = active and active[0].event.context.pop("stop_untold", False)
        told = {"stopped_by": "user"} if by_user else {}
        if alone := self._event_inbox.goes_alone:
            told["goes_alone"] = alone
        self.output_router.notify_activity(
            "interrupt", "[system] Processing interrupted", metadata=told or None
        )

    def _interrupt_active_turn(self) -> None:
        """Cancel the current controller and its foreground jobs."""
        already_requested = self._interrupt_requested
        self._interrupt_requested = True
        self.controller._interrupted = True
        self._interrupt_fence_wakeup.set()
        processing = getattr(self, "_processing_task", None)
        if processing and not processing.done() and not already_requested:
            request_cancellation(processing)
        for job_id in list(self._active_handles.keys()):
            self._interrupt_direct_job(job_id)

    def _cancel_job(self, job_id: str, job_name: str) -> None:
        """Cancel a single running job by ID (tool or sub-agent).

        Called from the TUI running panel click handler.
        """
        cancelled = self._interrupt_direct_job(job_id)

        if not cancelled:
            # Try executor (tools) first
            task = self.executor._tasks.get(job_id)
            if task and not task.done():
                request_cancellation(task)
                cancelled = True

            # Try sub-agent manager. Use cooperative cancellation so
            # any tokens accumulated before cancellation are preserved in
            # the final SubAgentResult and session trace.
            if not cancelled:
                sa_task = self.subagent_manager._tasks.get(job_id)
                if sa_task and not sa_task.done():
                    job = self.subagent_manager._jobs.get(job_id)
                    if job and hasattr(job, "subagent"):
                        job.subagent.cancel()
                    request_cancellation(sa_task)
                    cancelled = True

        if cancelled:
            logger.info(
                "Job cancelled via TUI",
                job_id=job_id,
                job_name=job_name,
                agent_name=self.config.name,
            )
            # Notify output so the running panel updates
            self.output_router.notify_activity(
                "job_cancel_requested",
                f"Cancellation requested: {job_name}",
                metadata={"job_id": job_id, "job_name": job_name},
            )

    def _background_mover(self, job_id: str) -> Callable[[], bool] | None:
        """What moves a call of this turn to the background, if that is possible."""
        handle = self._active_handles.get(job_id)
        if handle is None or not self.config.background_jobs:
            return None
        return lambda: handle.promoted or self._promote_handle(job_id)

    def _promote_handle(self, job_id: str) -> bool:
        """Promote a direct task to background. Thread-safe (TUI + API)."""
        handle = self._active_handles.get(job_id)
        if not handle:
            return False

        def promote_if_unclaimed() -> bool:
            if (
                self._active_handles.get(job_id) is not handle
                or self._direct_job_meta.get(job_id, {}).get("settlement_owner")
                == "finalizer"
            ):
                return False
            if not handle.promote():
                return False
            self.executor.let_go(job_id)
            self.output_router.notify_activity(
                "task_promoted",
                f"[{job_id}] Moved to background",
                metadata={"job_id": job_id},
            )
            logger.info("Task promoted", job_id=job_id)
            return True

        # Thread-safe promotion: asyncio.Event.set() must run on the
        # event loop thread. TUI calls this from Textual's thread.
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            # TUI thread — schedule on the loop captured at ``start()``.
            # ``asyncio.get_event_loop()`` is unsafe on Python 3.14+.
            loop = getattr(self, "_loop", None)
            if loop is None or loop.is_closed():
                try:
                    loop = asyncio.get_event_loop()
                except RuntimeError:
                    return False
            loop.call_soon_threadsafe(promote_if_unclaimed)
            return True
        return promote_if_unclaimed()
