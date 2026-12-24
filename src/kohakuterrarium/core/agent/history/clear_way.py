"""The ``on_busy="clear"`` flow for edit / regenerate ("clear the way").

Interrupts the active turn, cancels or waits out jobs and compaction, then
lets the mutation install its rerun envelope at the inbox front so the rerun
runs before every queued event. The default ``on_busy="reject"`` behaviour
lives in :mod:`core.agent.history.messages` and shares the consumer hold
defined here.
"""

import asyncio
from typing import Any

from kohakuterrarium.core.agent.lifecycle import wait_for_turn_completion
from kohakuterrarium.core.event_inbox import TurnOutcome
from kohakuterrarium.errors import HistoryMutationConflictError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_SETTLE_TIMEOUT_S = 10.0
_COMPACT_SPLICE_TIMEOUT_S = 30.0
_WAIT_TIMEOUT_S = 600.0
_MAX_CLEAR_PASSES = 3
_QUIESCENT_TIMEOUT_S = 10.0


class AgentClearWayMixin:
    """Hold the event consumer, settle the busy obstacles, then rerun."""

    def _job_info(self, job_id: str) -> dict[str, Any]:
        """Build the contract's ``JobInfo`` dict for one running job."""
        meta = getattr(self, "_direct_job_meta", {}).get(job_id) or {}
        kind = meta.get("kind") or (
            "subagent" if job_id.startswith("agent_") else "tool"
        )
        name = meta.get("name")
        if not name:
            status = None
            for candidate in self._running_job_statuses():
                if candidate.job_id == job_id:
                    status = candidate
                    break
            name = status.type_name if status is not None else kind
        return {
            "job_id": job_id,
            "name": name,
            "kind": kind,
            "turn_index": getattr(self, "_job_spawn_turn", {}).get(job_id),
        }

    def _running_job_statuses(self) -> list[Any]:
        statuses: list[Any] = []
        executor = getattr(self, "executor", None)
        if executor is not None:
            statuses.extend(executor.get_running_jobs())
        manager = getattr(self, "subagent_manager", None)
        if manager is not None:
            statuses.extend(manager.get_running_jobs())
        return statuses

    def _running_job_ids(self) -> set[str]:
        """Live jobs the agent can see, promoted handles included.

        A handle whose task is done but not yet cleared (and not
        promoted) is not running: its result already exists, nothing
        will deliver it late, and counting it makes the clear flow's
        wait mode refuse with a spurious immediate ``jobs_running``."""
        ids = {status.job_id for status in self._running_job_statuses()}
        for job_id, handle in getattr(self, "_active_handles", {}).items():
            if handle.promoted or not handle.done:
                ids.add(job_id)
        return ids

    async def _clear_the_way(self, *, target_turn_index: int | None) -> None:
        """Make the agent idle for a history mutation, then keep it parked.

        Pass order: interrupt the active turn and await its settlement →
        cancel the discarded turns' jobs → wait out compaction → park the
        consumer. Jobs spawned in RETAINED turns keep running (PR3: their
        results arrive as separate messages; the edit does not affect
        them). Each pass re-checks every obstacle (jobs, turn, finalizers
        AND compaction — an interrupted turn's end can start auto-compact
        after the compaction wait) and loops until all are idle. Returns
        with the consumer hold still set: the caller installs the rerun
        envelope at the inbox front and then calls
        :meth:`_release_consumer_hold`.
        The hold is released here on every failing path."""
        self._ensure_clearable()
        hold = self._acquire_consumer_hold()
        try:
            self._clear_discard_floor = target_turn_index
            settled = False
            for _ in range(_MAX_CLEAR_PASSES):
                await self._settle_active_turn()
                await self._settle_jobs(target_turn_index)
                await self._settle_compaction()
                await self._await_consumer_quiescent(hold)
                if not self._busy_for_clear():
                    settled = True
                    break
            if not settled:
                raise HistoryMutationConflictError(
                    "The previous turn is still finishing; retry after it stops",
                    code="turn_finishing",
                )
            self._sweep_discarded_notifications(target_turn_index)
        except BaseException:
            if self._consumer_hold is hold:
                self._release_consumer_hold()
            raise

    def _busy_for_clear(self) -> bool:
        """True while any obstacle the mutation must wait out remains.

        Retained-turn jobs are NOT obstacles (PR3): they keep running
        through the mutation and deliver later as separate messages."""
        running = self._running_job_ids()
        target = getattr(self, "_clear_discard_floor", None)
        discarded_running = running and any(
            self._job_discarded(job_id, target) for job_id in running
        )
        return bool(
            discarded_running
            or self._turn_in_flight()
            or getattr(self, "_interrupt_finalizers", ())
            or self._compaction_in_flight()
        )

    def _compaction_in_flight(self) -> bool:
        """True while a compaction round can still splice the conversation."""
        manager = getattr(self, "compact_manager", None)
        return manager is not None and bool(getattr(manager, "is_compacting", False))

    def _ensure_clearable(self) -> None:
        """Paused / stopped agents never enter the clear flow."""
        if getattr(self, "_paused", False):
            raise HistoryMutationConflictError(
                "Cannot rerun conversation while the agent is paused",
                code="paused",
            )
        if not getattr(self, "_running", True):
            raise HistoryMutationConflictError(
                "Cannot rerun conversation while the agent is not running",
                code="not_running",
            )

    def _acquire_consumer_hold(self) -> asyncio.Event:
        """Park the event consumer before it drains anything else."""
        hold = getattr(self, "_consumer_hold", None)
        if hold is None:
            hold = asyncio.Event()
            self._consumer_hold = hold
            self._event_inbox.wake()
        return hold

    def _release_consumer_hold(self) -> None:
        """Let the consumer drain again; a parked one wakes immediately.

        The discard floor lives exactly as long as the hold: dropping it
        earlier reopens the late-notification window between the clear
        and the rerun envelope's staging."""
        hold = getattr(self, "_consumer_hold", None)
        if hold is not None:
            hold.set()
        self._consumer_hold = None
        self._clear_discard_floor = None
        self._event_inbox.wake()

    def _turn_in_flight(self) -> bool:
        """True while a turn's processing still holds the loop."""
        return (
            getattr(self, "_active_event_run", None) is not None
            or getattr(self, "_turn_completion", None) is not None
        )

    async def _await_consumer_quiescent(self, hold: asyncio.Event) -> None:
        """Wait until the consumer parks on the hold with nothing drained.

        A pause surfacing mid-wait answers ``paused`` — the user paused the
        agent and must resume it before the mutation can continue."""
        if getattr(self, "_paused", False):
            self._release_consumer_hold()
            raise HistoryMutationConflictError(
                "Cannot rerun conversation while the agent is paused",
                code="paused",
            )
        quiescent = getattr(self, "_consumer_quiescent", None)
        if quiescent is None:
            return
        if quiescent.is_set():
            return
        wait_task = asyncio.ensure_future(quiescent.wait())
        hold_task = asyncio.ensure_future(hold.wait())
        try:
            done, _ = await asyncio.wait(
                {wait_task, hold_task}, timeout=_QUIESCENT_TIMEOUT_S
            )
        finally:
            for task in (wait_task, hold_task):
                if not task.done():
                    task.cancel()
        if getattr(self, "_paused", False):
            self._release_consumer_hold()
            raise HistoryMutationConflictError(
                "Cannot rerun conversation while the agent is paused",
                code="paused",
            )
        if hold_task in done:
            return
        if wait_task in done and await wait_task:
            return
        self._release_consumer_hold()
        raise HistoryMutationConflictError(
            "The previous turn is still finishing; retry after it stops",
            code="turn_finishing",
        )

    async def _settle_jobs(self, target_turn_index: int | None) -> None:
        """Cancel the discarded turns' jobs; retained jobs keep running.

        PR3: a job spawned in a RETAINED turn survives the mutation — its
        spawning turn stays in history and its result arrives later as a
        separate, unpaired message. Only jobs whose spawning turn the
        mutation discards are cancelled (their output would fold into a
        turn that will never commit)."""
        running = self._running_job_ids()
        if not running:
            return
        discarded = {
            job_id
            for job_id in running
            if self._job_discarded(job_id, target_turn_index)
        }
        if discarded:
            await self._cancel_discarded_jobs(discarded)

    def _job_discarded(self, job_id: str, target_turn_index: int | None) -> bool:
        """True when the job was spawned by a turn the mutation discards."""
        if target_turn_index is None:
            return False
        spawn_turn = getattr(self, "_job_spawn_turn", {}).get(job_id)
        if spawn_turn is None:
            return False
        return spawn_turn >= target_turn_index

    async def _cancel_discarded_jobs(self, job_ids: set[str]) -> None:
        """Cancel the jobs the discarded turns spawned and drop their output.

        ``_cleared_job_ids`` entries stay until the job's queued notification
        is dropped or its tracking is cleared: late cancellation notices
        arrive over several callback hops and still need the marker."""
        self._cleared_job_ids.update(job_ids)
        for env in self._event_inbox.remove_where(self._is_cleared_job_event):
            if env.future is not None and not env.future.done():
                env.future.set_result(
                    TurnOutcome(status="cancelled", was_primary=False)
                )
        for job_id in job_ids:
            info = self._job_info(job_id)
            self._cancel_job(job_id, info["name"])
        await self._await_jobs_settled(job_ids)
        for task in list(getattr(self, "_interrupt_finalizers", ())):
            await asyncio.wait({task}, timeout=_SETTLE_TIMEOUT_S)

    def _sweep_discarded_notifications(self, target_turn_index: int | None) -> None:
        """Drop queued notifications of jobs the discarded turns spawned.

        Runs after the consumer is quiescent — requeued batch envelopes
        only live in the inbox then — and right before the rerun envelope
        is staged. Notifications carry ``spawned_in_turn`` (stamped by
        ``_on_bg_complete`` before the spawn-turn entry pops), so a
        notification queued for an already-finished discarded job is
        still caught."""
        if target_turn_index is None:
            return
        for env in self._event_inbox.remove_where(
            lambda ev: self._is_discarded_notification(ev, target_turn_index)
        ):
            if env.future is not None and not env.future.done():
                env.future.set_result(
                    TurnOutcome(status="cancelled", was_primary=False)
                )
            job_id = getattr(env.event, "job_id", None)
            if job_id:
                self._cleared_job_ids.discard(job_id)

    def _is_discarded_notification(self, event: Any, target_turn_index: int) -> bool:
        """Match a queued notification whose spawned turn is discarded."""
        if event.type not in ("tool_complete", "subagent_output"):
            return False
        context = getattr(event, "context", None) or {}
        spawn_turn = context.get("spawned_in_turn")
        if isinstance(spawn_turn, int) and spawn_turn >= target_turn_index:
            return True
        job_id = getattr(event, "job_id", None) or context.get("job_id", "")
        return job_id in getattr(self, "_cleared_job_ids", set())

    def _is_cleared_job_event(self, event: Any) -> bool:
        """Match queued completion notifications of cleared jobs."""
        if event.type not in ("tool_complete", "subagent_output"):
            return False
        job_id = getattr(event, "job_id", None) or (event.context or {}).get(
            "job_id", ""
        )
        return job_id in getattr(self, "_cleared_job_ids", set())

    async def _await_jobs_settled(
        self, job_ids: set[str], *, timeout_s: float | None = _SETTLE_TIMEOUT_S
    ) -> None:
        """Wait until every job task finishes or leaves tracking.

        ``timeout_s`` bounds the wait; the clear flow's ``wait`` mode uses
        ``_WAIT_TIMEOUT_S`` (10 min) so a stateful or interactive job can
        only stall the mutation for that long before the user gets the
        decision dialog again."""
        deadline = (
            asyncio.get_running_loop().time() + timeout_s
            if timeout_s is not None
            else None
        )
        while True:
            tasks = []
            executor = getattr(self, "executor", None)
            manager = getattr(self, "subagent_manager", None)
            for job_id in job_ids:
                task = None
                if executor is not None:
                    task = executor._tasks.get(job_id)
                if task is None and manager is not None:
                    task = manager._tasks.get(job_id)
                if task is not None and not task.done():
                    tasks.append(task)
            if not tasks:
                return
            remaining = (
                deadline - asyncio.get_running_loop().time()
                if deadline is not None
                else None
            )
            if remaining is not None and remaining <= 0:
                logger.warning(
                    "Cleared jobs did not settle in time",
                    job_ids=sorted(job_ids),
                )
                return
            await asyncio.wait(
                {asyncio.ensure_future(t) for t in tasks}, timeout=remaining
            )

    async def _settle_active_turn(self) -> None:
        """Interrupt the generating turn and await its settlement."""
        completion = getattr(self, "_turn_completion", None)
        in_flight = self._turn_in_flight()
        if not in_flight:
            return
        self.interrupt(by_user=False)
        if (
            completion is not None
            or getattr(self, "_turn_completion", None) is not None
        ):
            await wait_for_turn_completion(
                self, getattr(self, "_turn_completion", None) or completion
            )
        await self._await_interrupt_settlement()

    async def _await_interrupt_settlement(self) -> None:
        """Wait (bounded) until interrupted-turn job finalizers settle.

        Turns interrupted with foreground tools leave finalizer tasks that
        drain results before the turn truly ends; the final safety check
        (``require_no_running_jobs``) treats pending finalizers as
        ``interrupt_settling``, so the clear flow must wait them out."""
        if not getattr(self, "_interrupt_finalizers", ()):
            return
        wakeup = getattr(self, "_interrupt_fence_wakeup", None)
        deadline = asyncio.get_running_loop().time() + _SETTLE_TIMEOUT_S
        while self._interrupt_finalizers:
            error = getattr(self, "_interrupt_finalizer_error", None)
            if error:
                raise HistoryMutationConflictError(
                    "Interrupted job settlement failed while clearing the way",
                    code="interrupt_settling",
                )
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                raise HistoryMutationConflictError(
                    "Interrupted job settlement failed while clearing the way",
                    code="interrupt_settling",
                )
            if wakeup is not None:
                wakeup.clear()
                try:
                    await asyncio.wait_for(wakeup.wait(), timeout=remaining)
                except asyncio.TimeoutError:
                    pass
            else:
                await asyncio.sleep(min(remaining, 0.05))

    async def _settle_compaction(self) -> None:
        """Cancel a running compaction round; wait only for an active splice.

        The edit is about to replace the history a running round is
        summarizing, so its result would mostly be discarded anyway: cancel
        it and continue immediately. The splice phase is an atomic,
        sub-second conversation swap that cannot be interrupted — wait for
        that one, bounded; a splice that outlives the bound refuses with
        ``compaction_running`` (the default reject behaviour)."""
        manager = getattr(self, "compact_manager", None)
        if manager is None or not manager.is_compacting:
            return
        if not getattr(manager, "_splicing", False):
            try:
                await manager.cancel_compaction()
                return
            except HistoryMutationConflictError as exc:
                if exc.code != "compaction_finishing":
                    raise
                # The splice started between the check and the cancel.
        try:
            await asyncio.wait_for(
                manager.wait_for_current(), timeout=_COMPACT_SPLICE_TIMEOUT_S
            )
        except asyncio.TimeoutError as exc:
            raise HistoryMutationConflictError(
                "Cannot change conversation history while compaction is running",
                code="compaction_running",
            ) from exc
