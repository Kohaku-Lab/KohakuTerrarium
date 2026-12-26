"""Agent interrupt, per-job cancel and foreground-to-background promotion."""

import asyncio
from collections.abc import Callable
from typing import Any

import karyo.creature.core as core

from kohakuterrarium.core.agent.turn.choosing import opening
from kohakuterrarium.core.agent.turn.steps.running import RunningTurn
from kohakuterrarium.core.asyncio_compat import request_cancellation
from kohakuterrarium.core.events import EventType
from kohakuterrarium.core.incoming.inbox import EventEnvelope
from kohakuterrarium.core.incoming.pending import pending_id_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class AgentInterruptMixin:
    """Stop the active turn, cancel single jobs, promote direct jobs."""

    running_turn: RunningTurn | None

    def _init_interrupt_state(self) -> None:
        # A message the turn makes way for as soon as it is there.
        self._goes_first = ""
        self._branch_request_id: str | None = None
        self._branch_execution_error: tuple[str | None, str] | None = None

    def interrupt(self, *, send_now: bool | str = False, by_user: bool = True) -> bool:
        """Cancel the active turn; background jobs untouched. False when it goes on.

        ``send_now`` makes way for a message of the user: with it the model is
        told which requests were cut off, so that it returns to them. As the
        pending id of a message it sends that one alone and leaves the others
        waiting; the turn goes on when the message is in it already, and until it
        is there. Without ``send_now`` the conversation says that the user
        stopped, unless not ``by_user``.

        What waits opens the next turn. Queued Drive deliveries are dropped
        WITHOUT running and settle as user-interrupted, so the dispatcher pauses
        their drive until the user's next turn."""
        self._goes_first = ""
        stop = core.StopTurn(for_waiting=bool(send_now))
        if isinstance(send_now, str) and send_now:
            env = self._event_inbox.find(send_now)
            if env is None or any(
                one.goes_first for one in self._event_inbox.envelopes()
            ):
                self._goes_first = send_now
                return False
            env.alone = True
            stop = core.StopTurn(for_event=env)
        self._note_cut_off(bool(send_now))
        if (turn := self.running_turn) is not None:
            turn.primary.context["interrupted_by_user"] = True
            if by_user and not send_now:
                turn.primary.context["stop_untold"] = True
        elif not send_now and (
            self.in_turn or any(c.stopped_with_turn for c in self.model_calls.values())
        ):
            # A turn that is about to open, or waits for what the last stop left behind.
            for env in opening(self._event_inbox.envelopes()):
                env.stopped = True
        self._stop_turn(stop)
        if self.plugins:
            asyncio.create_task(self.plugins.notify("on_interrupt"))
        logger.info("Agent interrupted", agent_name=self.config.name)
        return True

    def _stop_turn(self, *stops: Any) -> None:
        """Have the running turn end, unless it is about to."""
        turn = self.running_turn
        if turn is not None and not turn.how:
            turn.stopping = True
        self.loop.step(*stops)

    def _stop_for(self, request: EventEnvelope | None) -> bool:
        """Stop the running turn for ``request``, or for work that followed from one.

        What others said to that turn is answered in the next one. False when the turn
        is all theirs: then it goes on.
        """
        turn = self.running_turn
        if turn is None:
            return False
        gone = [
            env
            for env in turn.run
            if env is request
            or env.withdrawn
            or env.event.type == EventType.TOOL_COMPLETE
        ]
        if not gone:
            return False
        others = [
            env
            for env in turn.run[turn.answered :]
            if self._running and not any(env is one for one in gone)
        ]
        stops = [core.DropEvent(env, True) for env in gone]
        self._stop_turn(*stops)
        for env in others:
            self._event_inbox.put(self._still_waits(env, request))
        return True

    def _tell_interrupted(self) -> None:
        """Announce the interrupt, with ``stopped_by`` when the user stopped.

        ``goes_alone`` names the message that opens the next turn by itself.
        """
        by_user = self.running_turn.primary.context.pop("stop_untold", False)
        told = {"stopped_by": "user"} if by_user else {}
        first = next((e for e in self._event_inbox.envelopes() if e.alone), None)
        if first is not None:
            told["goes_alone"] = pending_id_of(first.event)
        self.output_router.notify_activity(
            "interrupt", "[system] Processing interrupted", metadata=told or None
        )

    def stop_awaited_call(self, job_id: str) -> bool:
        """Stop a call that the turn waits for, which then reads that it was stopped;
        false for any other job."""
        call = self.model_calls.get(job_id)
        if call is None or not (call.number and call.is_awaited and call.runs):
            return False
        call.stop()
        self.stop_call(call)
        return True

    def _cancel_job(self, job_id: str, job_name: str) -> None:
        """Cancel a single running job by ID (tool or sub-agent).

        Called from the TUI running panel click handler.
        """
        call = self.model_calls.get(job_id)
        if call is not None and call.runs:
            call.stop()
            self.stop_call(call)
            cancelled = True
        else:
            task = self.executor.get_task(job_id)
            cancelled = task is not None and not task.done()
            if cancelled:
                request_cancellation(task)
            else:
                cancelled = self.subagent_manager.request_cancel(job_id)
        if not cancelled:
            return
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
        if job_id not in self.model_calls or not self.config.background_jobs:
            return None
        return lambda: self._promote_handle(job_id)

    def _promote_handle(self, job_id: str) -> bool:
        """Move a call that the turn waits for to the background. Thread-safe."""
        call = self.model_calls.get(job_id)
        if call is None:
            return False

        def move() -> bool:
            if call.background:
                return True
            if not call.runs or call.stopped_at is not None or not call.number:
                return False
            self.loop.step(core.MoveToBackground(call.number))
            if call.background:
                self.executor.let_go(job_id)
            return call.background

        try:
            asyncio.get_running_loop()
        except RuntimeError:
            # A front end in a thread of its own: this happens in the loop that
            # ``start()`` was called in.
            if self._event_loop is None or self._event_loop.is_closed():
                return False
            self._event_loop.call_soon_threadsafe(move)
            return True
        return move()
