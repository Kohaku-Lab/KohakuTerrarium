"""Agent lifecycle helpers.

Centralizes warm-pause and orderly shutdown behavior for agents.
"""

import asyncio
from collections.abc import Container
from typing import Any, Awaitable

import karyo.creature.core as core

from kohakuterrarium.errors import (
    ConflictError,
    InvalidRequestError,
    ShutdownIncompleteError,
)
from kohakuterrarium.core.asyncio_compat import request_cancellation
from kohakuterrarium.core.agent.restore_hold import RestoreHold
from kohakuterrarium.core.agent.shutdown import (
    FORCE_SETTLE_SECONDS,
    JOIN_SLACK_SECONDS,
    AbandonedTask,
    ShutdownDeadline,
    ShutdownReport,
    ShutdownState,
    log_late_failure,
    spawn_stage,
)
from kohakuterrarium.core.agent.turn.course import NOT_STARTED, PAUSED, RESTORING
from kohakuterrarium.core.agent.turn.input import stop_input
from kohakuterrarium.core.agent.turn.waiting import is_from_teammate
from kohakuterrarium.core.jobs.ending import Ending
from kohakuterrarium.core.jobs.job import AGENT_STOPPED, JobState, running_jobs
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

TURN_END_WAIT_SECONDS = 10.0


class AgentLifecycleMixin:
    """Provide warm-pause and orderly shutdown behavior for an agent."""

    plugins: Any
    compact_manager: Any
    llm: Any
    output_router: Any
    subagent_manager: Any
    trigger_manager: Any
    input: Any
    config: Any
    _running: bool
    _paused: bool
    _shutdown_event: Any

    async def interrupt_and_wait(
        self,
        *,
        timeout: float = 10.0,
        send_now: bool | str = False,
        by_user: bool = True,
    ) -> None:
        """Interrupt the running turn and wait until it is over."""
        turn = self.running_turn
        if not self.interrupt(send_now=send_now, by_user=by_user) or turn is None:
            return
        await self.turn_ended(turn, timeout=timeout)

    async def stop_answering_teammates(self, *, only_that: bool = False) -> bool:
        """Stop the turn, and have what teammates sent wait for the next one.

        A message of the user, a timer or a job opens that. ``only_that``: a turn that
        answers somebody else goes on. False when nothing was stopped.
        """
        self._event_inbox.set_aside(is_from_teammate)
        self.reads_later.leave_to_next()
        run = self.running_turn.run if self.running_turn is not None else []
        others = any(not is_from_teammate(env.event) for env in run)
        if not run or (only_that and others):
            return False
        await self.interrupt_and_wait()
        return True

    @property
    def paused(self) -> bool:
        """Return whether the agent is warm-paused and rejecting new turns."""
        return getattr(self, "_paused", False)

    def pause(self) -> None:
        """Idempotently pause admission and triggers while queued events remain pending."""
        if getattr(self, "_paused", False):
            return
        self._paused = True
        self.loop.hold(PAUSED)
        self.trigger_manager.suspend_all()
        self._schedule_waiting()
        self._note_paused()
        logger.info("Agent paused", agent_name=self.config.name)

    def resume(self) -> None:
        """Idempotently resume triggers and drain events queued during the pause."""
        if not getattr(self, "_paused", False):
            return
        self._paused = False
        self._note_paused()
        self.trigger_manager.resume_all()
        self.loop.let_go(PAUSED)
        logger.info("Agent resumed", agent_name=self.config.name)

    def _note_paused(self) -> None:
        if self._session_output is not None:
            self._session_output.mark_paused(self._paused)

    def keep_first_task(self, known: dict[str, Any]) -> None:
        """Have the session know what this creature owes its creator."""
        if self._session_output is not None:
            self._session_output.mark_first_task(known)

    def hold_turns(self, store: Any) -> None:
        """Queue every event until :meth:`release_turns`; ``store`` attaches later.

        Meanwhile plugins read their state from ``store`` and their writes wait, and
        it says whether the clock wakes the creature.
        """
        self._restore_hold = RestoreHold(store)
        self.trigger_manager.returns_to = store
        self.loop.hold(RESTORING)

    def release_turns(self) -> None:
        """Store the held plugin state and process the queued events."""
        hold, self._restore_hold = self._restore_hold, None
        self.trigger_manager.returns_to = None
        if hold is None:
            return
        hold.commit()
        self.loop.let_go(RESTORING)

    async def stop(
        self, *, grace: float | None = None, force: bool = False
    ) -> ShutdownReport:
        """Stop all agent modules once; concurrent and repeated callers join it.

        ``grace`` bounds caller waiting with one deadline shared by every stage;
        later requests may only tighten it. ``force`` authorises one escalated
        cancellation of work still running at the deadline and needs a bounded
        deadline. Returns a settled ``ShutdownReport``; raises
        ``ShutdownIncompleteError`` when work was forced or abandoned. Without
        ``grace`` the shutdown waits for cooperative settlement indefinitely.
        """
        if grace is not None and grace < 0:
            raise InvalidRequestError("grace must be a non-negative number of seconds")
        state: ShutdownState | None = getattr(self, "_shutdown_state", None)
        if force and grace is None and (state is None or not state.deadline.bounded):
            raise InvalidRequestError("force=True requires a grace deadline")
        if state is None:
            state = ShutdownState(ShutdownDeadline(grace), force_requested=force)
            state.done = asyncio.get_running_loop().create_future()
            self._shutdown_state = state
            return await self._own_shutdown(state)
        if grace is not None:
            state.deadline.tighten(grace)
        if force:
            state.force_requested = True
            state.deadline.wake()
        if not state.done.done():
            await self._join_shutdown(state)
        elif force and not state.forced and state.live_abandoned():
            await self._escalate_abandoned(state)
        if not state.done.cancelled() and state.done.exception() is not None:
            raise state.done.exception()
        return self._shutdown_outcome(state)

    async def _own_shutdown(self, state: ShutdownState) -> ShutdownReport:
        """Run the shutdown this caller started and publish its outcome."""
        try:
            await self._stop_inner(state)
        except BaseException as exc:
            self._shutdown_state = None
            if not state.done.done():
                state.done.set_exception(exc)
                state.done.exception()
            raise
        state.done.set_result(None)
        self._stopped = True
        if state.errors and not (state.abandoned or state.forced):
            # A failed but settled stop may be retried, e.g. to close providers.
            self._shutdown_state = None
            self._stopped = False
        return self._shutdown_outcome(state)

    async def _join_shutdown(self, state: ShutdownState) -> None:
        """Wait for an in-flight shutdown, bounded by its shared deadline."""
        while not state.done.done():
            remaining = state.deadline.remaining()
            budget = (
                None
                if remaining is None
                else remaining + FORCE_SETTLE_SECONDS + JOIN_SLACK_SECONDS
            )
            woke = await state.deadline.wait_change(state.done, budget)
            if not woke and not state.done.done():
                self._mark_expired(state, "shutdown")
                raise ShutdownIncompleteError(state.build_report())

    def _shutdown_outcome(self, state: ShutdownState) -> ShutdownReport:
        """Return the settled report or raise the highest-precedence failure."""
        report = state.report = state.build_report()
        if not report.settled:
            cause = state.errors[0] if state.errors else None
            raise ShutdownIncompleteError(report) from cause
        if state.errors:
            raise state.errors[0]
        return report

    def _prepare_restart(self) -> None:
        """Clear a finished shutdown so ``start`` can run the agent again."""
        state: ShutdownState | None = getattr(self, "_shutdown_state", None)
        if state is None:
            return
        if state.done is not None and not state.done.done():
            raise ConflictError("The agent is still stopping")
        if live := state.live_abandoned():
            raise ConflictError(
                "A previous shutdown abandoned work that is still running: "
                + ", ".join(item.label for item in live)
            )
        self._shutdown_state = None
        self._restore_sinks()
        if self.loop.in_turn:
            # Its turn was given up; what was set aside is read all the same.
            kept = self._event_inbox.aside
            self.loop.renew()
            self.model_calls.clear()
            self.running_turn = None
            for env in kept:
                self._event_inbox.put(env)

    def _revoke_sinks(self) -> None:
        """Close the conversation and outputs to writes from abandoned work."""
        router = getattr(self, "output_router", None)
        if callable(getattr(router, "revoke", None)):
            router.revoke()
        conversation = getattr(getattr(self, "controller", None), "conversation", None)
        if callable(getattr(conversation, "seal", None)):
            conversation.seal()

    def _restore_sinks(self) -> None:
        """Reopen the sinks a previous incomplete shutdown revoked."""
        router = getattr(self, "output_router", None)
        if callable(getattr(router, "restore", None)):
            router.restore()
        conversation = getattr(getattr(self, "controller", None), "conversation", None)
        if callable(getattr(conversation, "unseal", None)):
            conversation.unseal()

    def _mark_expired(self, state: ShutdownState, stage: str) -> None:
        """Record the first stage that hit the deadline and revoke the sinks."""
        if state.expired_stage is not None:
            return
        state.expired_stage = stage
        self._revoke_sinks()
        logger.warning(
            "Shutdown deadline expired; abandoning unsettled work",
            agent_name=self.config.name,
            stage=stage,
        )

    def _abandon(
        self, state: ShutdownState, labelled: dict[asyncio.Task, str], stage: str
    ) -> None:
        """Stop waiting for ``labelled`` tasks and report them as abandoned."""
        if not labelled:
            return
        self._mark_expired(state, stage)
        known = {id(item.task) for item in state.abandoned}
        for task, label in labelled.items():
            if id(task) in known:
                continue
            state.abandoned.append(AbandonedTask(label, task))
            task.add_done_callback(log_late_failure)

    async def _join_work(
        self, state: ShutdownState, labelled: dict[asyncio.Task, str], stage: str
    ) -> None:
        """Join cancelled work until the deadline; escalate or abandon the rest."""
        pending = await state.deadline.join(set(labelled), force=state.forced)
        if pending and state.force_requested and state.deadline.bounded:
            state.forced = True
            state.deadline.open_force_window()
            for task in pending:
                # Explicit escalation deliberately repeats cancellation.
                task.cancel()
            pending = await state.deadline.join(pending, force=True)
        self._abandon(state, {task: labelled[task] for task in pending}, stage)

    async def _run_stage(
        self, state: ShutdownState, name: str, awaitable: Awaitable[Any]
    ) -> Any:
        """Run one cleanup stage, abandoning it uncancelled at the deadline.

        An unbounded shutdown awaits the stage inline, so it never yields to
        the loop before cancelling the live turn.
        """
        if not state.deadline.bounded:
            return await awaitable
        task = spawn_stage(f"{self.config.name}:{name}", awaitable)
        pending = await state.deadline.join({task}, force=state.forced)
        if pending:
            self._abandon(state, {task: f"stage:{name}"}, name)
            return None
        return task.result()

    async def _escalate_abandoned(self, state: ShutdownState) -> None:
        """Force-cancel work that a finished, incomplete shutdown left running."""
        live = {
            item.task
            for item in state.live_abandoned()
            if not item.label.startswith("stage:")
        }
        state.forced = True
        if not live:
            return
        state.deadline.open_force_window()
        for task in live:
            task.cancel()
        await state.deadline.join(live, force=True)

    async def _stop_inner(self, state: ShutdownState) -> None:
        logger.info("Stopping agent", agent_name=self.config.name)

        await self._end_background_subagents(state)

        # Job terminals require both the running state and output router to remain live.
        had_calls = self._end_jobs_for_stop()

        self._running = False
        self._shutdown_event.set()
        for name in ("_idle_watch", "_idle_compacting"):
            if (watch := getattr(self, name, None)) is not None:
                watch.cancel()
        self.loop.hold(NOT_STARTED)

        # Unwind a live turn before closing its sinks, but never self-cancel stop().
        current = asyncio.current_task()
        if self.loop.in_turn and not self.loop.is_current:
            self.loop.open_none()
            await self._unwind_turn(state)
        self._turn_all_away()

        if hasattr(self, "_mcp_manager") and self._mcp_manager:
            await self._run_stage(state, "mcp", self._end_mcp())

        await self._cancel_executor_tasks(state)
        await self._cancel_subagents(state)
        self.leave_place()
        await self._hear_ends(state)
        if had_calls and not state.abandoned:
            session_output = getattr(self, "_session_output", None)
            persist_snapshot = getattr(session_output, "on_processing_end", None)
            if callable(persist_snapshot):
                await self._run_stage(state, "persist_snapshot", persist_snapshot())
        if self.plugins:
            await self._run_stage(
                state, "plugin_stop_notify", self.plugins.notify("on_agent_stop")
            )
            await self._run_stage(state, "plugin_unload", self.plugins.unload_all())
        controller = getattr(self, "controller", None)
        given = getattr(controller, "given", None)
        if given is not None:
            given.cleanup()
        jobs = getattr(getattr(self, "executor", None), "job_store", None)
        if jobs is not None:
            jobs.discard_outputs()
        await self._run_stage(state, "triggers", self.trigger_manager.stop_all())
        await self._run_stage(state, "input", stop_input(self, current))
        if self.compact_manager:
            await self._run_stage(state, "compact", self.compact_manager.cancel())
        await self._run_stage(state, "output", self.output_router.stop())
        await self._close_providers(state)

    async def _end_mcp(self) -> None:
        if (start := getattr(self, "_mcp_start", None)) is not None:
            await start.close()
        await self._mcp_manager.shutdown()

    async def _unwind_turn(self, state: ShutdownState) -> None:
        """Stop the running turn and wait until it is over.

        Its request and its calls have the time that the stop itself has; what comes
        behind them, outputs, wiring and the session, has a limit in any case.
        """
        asks = self.loop.asks or self.loop.waits_for_model
        asking = self.loop.work if asks else None
        self._stop_turn(core.StopTurn())
        labelled = {
            call.task: f"job:{call.job_id}"
            for call in self.model_calls.values()
            if call.runs and not call.background
        }
        if asking is not None:
            labelled[asking] = "processing"
        for task, label in labelled.items():
            stage = "processing" if label == "processing" else "jobs"
            await self._join_work(state, {task: label}, stage)
        over = asyncio.ensure_future(self.loop.until_idle())
        if state.deadline.bounded:
            pending = await state.deadline.join({over}, force=state.forced)
        else:
            _, pending = await asyncio.wait({over}, timeout=TURN_END_WAIT_SECONDS)
        if not pending:
            return
        over.cancel()
        if not state.deadline.bounded:
            logger.warning(
                "Timed out waiting for turn finalization during stop",
                agent_name=self.config.name,
            )
            return
        self._mark_expired(state, "turn_finalization")
        work = self.loop.work
        behind = asking is not None and not asking.done()
        if work is not None and not work.done() and not behind:
            self._abandon(state, {work: "turn_finalization"}, "turn_finalization")
        self._give_turn_up()

    async def _close_providers(self, state: ShutdownState) -> None:
        """Close every distinct provider, keeping failed ones for a retry."""
        compact_llm = (
            getattr(self.compact_manager, "_llm", None)
            if self.compact_manager
            else None
        )
        providers = [*getattr(self, "_retired_llms", []), compact_llm, self.llm]
        shared = getattr(self, "_shared_llm", None)
        seen: set[int] = set() if shared is None else {id(shared)}
        failed: list[Any] = []
        for provider in providers:
            if provider is None or id(provider) in seen:
                continue
            seen.add(id(provider))
            if not hasattr(provider, "close"):
                continue
            try:
                await self._run_stage(state, "provider_close", provider.close())
            except Exception as exc:
                failed.append(provider)
                state.errors.append(exc)
        self._retired_llms = failed

    async def _end_background_subagents(self, state: ShutdownState) -> None:
        """Cancel the sub-agents no turn waits for and see their end recorded.

        They start no turn any more: nobody is told what they end with.
        """
        awaited = [one.job_id for one in self.model_calls.values() if one.is_awaited]
        tasks = self.subagent_manager.request_cancel_all(AGENT_STOPPED, skip=awaited)
        if not tasks:
            return
        for job_id in tasks:
            self._end_quietly(job_id)
        await self._join_work(
            state, {task: f"subagent:{one}" for one, task in tasks.items()}, "subagents"
        )
        await self._hear_ends(state, tasks)

    async def _hear_ends(
        self, state: ShutdownState, jobs: Container[str] | None = None
    ) -> None:
        """Wait until it is told how the calls have ended, or those of ``jobs``."""
        labelled = {
            call.follower: f"end:{call.job_id}"
            for call in self.loop.calls
            if not call.runs and (jobs is None or call.job_id in jobs)
        }
        if labelled:
            await self._join_work(state, labelled, "ends")

    def _end_jobs_for_stop(self) -> bool:
        """Tell of each running job once that it is interrupted; whether there were any.

        Those the turn waits for are told of when they have ended.
        """
        awaited = {
            one.job_id: one for one in self.model_calls.values() if one.is_awaited
        }
        for call in awaited.values():
            call.is_waited_out = True
            self.executor.stopped_because(call.job_id, AGENT_STOPPED)
        others = [job for job in running_jobs(self) if job.job_id not in awaited]
        for job in others:
            for runner in (self.executor, self.subagent_manager):
                runner.job_store.update_status(
                    job.job_id, state=JobState.CANCELLED, error=AGENT_STOPPED
                )
            ending = Ending(job.job_id, "interrupted", AGENT_STOPPED)
            call = self.model_calls.get(job.job_id)
            if call is not None:
                call.ending = ending
                self._tell_ended(call)
            else:
                self._tell_job_ended(ending, job.job_type.value, job.type_name)
            logger.info("Ended in-flight job on stop", job_id=job.job_id)
        return bool(awaited or others)

    async def _cancel_executor_tasks(self, state: ShutdownState | None = None) -> None:
        """Request cancellation of running tool jobs once and join them."""
        state = state or ShutdownState(ShutdownDeadline(None))
        executor = getattr(self, "executor", None)
        if executor is None:
            return
        labelled = {
            task: f"job:{job_id}"
            for job_id, task in executor._tasks.items()
            if not task.done()
        }
        if not labelled:
            return
        for job_id, task in list(executor._tasks.items()):
            if task in labelled:
                executor.stopped_because(job_id, AGENT_STOPPED)
                request_cancellation(task)
        await self._join_work(state, labelled, "jobs")

    async def _cancel_subagents(self, state: ShutdownState) -> None:
        """Request cancellation of sub-agents once, join them."""
        manager = self.subagent_manager
        request_all = getattr(manager, "request_cancel_all", None)
        if not callable(request_all):
            await self._run_stage(state, "subagents", manager.cancel_all())
            return
        labelled = {
            task: f"subagent:{job_id}"
            for job_id, task in request_all(AGENT_STOPPED).items()
        }
        if labelled:
            await self._join_work(state, labelled, "subagents")
