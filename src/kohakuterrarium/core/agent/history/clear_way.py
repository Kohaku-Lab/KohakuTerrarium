"""The ``on_busy="clear"`` flow for edit / regenerate ("clear the way").

Interrupts the active turn, cancels or waits out jobs and compaction, then
lets the mutation queue its rerun, which the loop opens before every other
event. The default ``on_busy="reject"`` behaviour lives in
:mod:`core.agent.history.messages`; both keep the way clear for as long as
they change the history.
"""

import asyncio
from typing import Any

from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.jobs.job import running_jobs
from kohakuterrarium.core.loop.calls import ModelCall
from kohakuterrarium.errors import HistoryMutationConflictError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_SETTLE_TIMEOUT_S = 10.0
_COMPACT_SPLICE_TIMEOUT_S = 30.0
_MAX_CLEAR_PASSES = 3


class AgentClearWayMixin:
    """Let no turn open, settle the busy obstacles, then rerun."""

    def _job_info(self, job_id: str) -> dict[str, Any]:
        """Build the contract's ``JobInfo`` dict for one running job."""
        kind, name = self.running_call(job_id)
        if not kind:
            kind = "subagent" if job_id.startswith("agent_") else "tool"
            running = {job.job_id: job.type_name for job in running_jobs(self)}
            name = running.get(job_id, kind)
        call = self.model_calls.get(job_id)
        turn = call.turn_index if call is not None else None
        return {"job_id": job_id, "name": name, "kind": kind, "turn_index": turn}

    async def _clear_the_way(self, *, target_turn_index: int | None) -> None:
        """Make the agent idle for a history mutation, and keep it so.

        Pass order: interrupt the active turn and await its end → cancel the
        jobs of the turns that go → wait out compaction. Jobs of turns that
        stay keep running: their results arrive as separate messages. Each
        pass checks every obstacle again, for the end of a turn can start
        a compaction. Returns while no turn may open: the caller queues the
        rerun and then calls :meth:`_open_the_way`, which this does itself on
        every failing path."""
        self._ensure_clearable()
        self._keep_way_clear()
        try:
            self._discards_from = target_turn_index
            for _ in range(_MAX_CLEAR_PASSES):
                await self._settle_active_turn()
                await self._settle_jobs()
                await self._settle_compaction()
                self._refuse_while_paused()
                if not self._busy_for_clear():
                    break
            else:
                raise HistoryMutationConflictError(
                    "The previous turn is still finishing; retry after it stops",
                    code="turn_finishing",
                )
            self._drop_discarded_reports()
        except BaseException:
            self._open_the_way()
            raise

    def _busy_for_clear(self) -> bool:
        """True while any obstacle the mutation must wait out remains."""
        manager = self.compact_manager
        return bool(
            self.in_turn
            or any(
                call.runs or call.stopped_with_turn for call in self._leaving_calls()
            )
            or (manager is not None and manager.is_compacting)
        )

    def _refuse_while_paused(self) -> None:
        if self._paused:
            raise HistoryMutationConflictError(
                "The creature is paused. Start it again first.",
                code="paused",
            )

    def _ensure_clearable(self) -> None:
        """Paused / stopped agents never enter the clear flow."""
        self._refuse_while_paused()
        if not self._running:
            raise HistoryMutationConflictError(
                "The creature is stopped. Start it again first.",
                code="not_running",
            )

    def _keep_way_clear(self) -> None:
        """Let no turn take an event until :meth:`_open_the_way`."""
        self.loop.keep_way_clear(True)

    def _open_the_way(self) -> None:
        """Let turns open again.

        What jobs of discarded turns end with counts again from then on, so that none
        slips in between the clearing and the rerun."""
        self._discards_from = None
        self.loop.keep_way_clear(False)

    async def _settle_active_turn(self) -> None:
        """Interrupt the generating turn and await its end."""
        if (turn := self.running_turn) is not None:
            self.interrupt(by_user=False)
            await self.turn_ended(turn, timeout=_SETTLE_TIMEOUT_S)
        try:
            await asyncio.wait_for(self.loop.until_idle(), _SETTLE_TIMEOUT_S)
        except asyncio.TimeoutError as exc:
            self._refuse_while_paused()
            raise HistoryMutationConflictError(
                "The previous turn is still finishing; retry after it stops",
                code="turn_finishing",
            ) from exc

    def _leaving_calls(self) -> list[ModelCall]:
        """The calls that were stopped with their turn, and those of turns which the
        mutation takes away."""
        return [
            call
            for call in self.model_calls.values()
            if call.stopped_with_turn or self._is_discarded(call)
        ]

    async def _settle_jobs(self) -> None:
        """Cancel the jobs of the discarded turns, and hear their ends told."""
        calls = self._leaving_calls()
        for call in calls:
            if not call.stopped_with_turn:
                self._cancel_job(call.job_id, call.name)
        ends = {call.follower for call in calls if call.follower is not None}
        if not ends:
            return
        _, late = await asyncio.wait(ends, timeout=_SETTLE_TIMEOUT_S)
        if late:
            logger.warning(
                "Cleared jobs did not settle in time",
                job_ids=sorted(call.job_id for call in calls if call.runs),
            )

    def _drop_discarded_reports(self) -> None:
        """Drop the queued ends of jobs that the discarded turns started."""
        self._event_inbox.remove_where(self._is_discarded_report, "cancelled")

    def _is_discarded_report(self, event: TriggerEvent) -> bool:
        turn = (event.context or {}).get("spawned_in_turn")
        return (
            event.type == EventType.TOOL_COMPLETE
            and self._discards_from is not None
            and isinstance(turn, int)
            and turn >= self._discards_from
        )

    async def _settle_compaction(self) -> None:
        """Cancel a running compaction round; wait only for an active splice.

        The edit is about to replace the history a running round is
        summarizing, so its result would mostly be discarded anyway: cancel
        it and continue immediately. The splice phase is an atomic,
        sub-second conversation swap that cannot be interrupted — wait for
        that one, bounded; a splice that outlives the bound refuses with
        ``compaction_running`` (the default reject behaviour)."""
        manager = self.compact_manager
        if manager is None or await manager.cancel_compaction():
            return
        try:
            await asyncio.wait_for(
                manager.wait_for_current(), timeout=_COMPACT_SPLICE_TIMEOUT_S
            )
        except asyncio.TimeoutError as exc:
            raise HistoryMutationConflictError(
                "The conversation is being compacted. Try again once that is done.",
                code="compaction_running",
            ) from exc


__all__ = ["AgentClearWayMixin"]
