"""Ends a creature by itself when one of its ``termination`` limits is reached."""

import asyncio
from typing import Any

from kohakuterrarium.core.agent.turn.input import end_input_read
from kohakuterrarium.core.budget import BudgetExhausted
from kohakuterrarium.core.termination import TerminationChecker
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How often a waiting creature looks at its ``idle_timeout``, in seconds.
_LOOK_S = 1.0


class AgentEndingMixin:
    """Check the limits of the creature, say which one was reached, and end it."""

    config: Any
    _running: bool
    _termination_checker: TerminationChecker | None
    _turn_stopped: str
    _idle_watch: asyncio.Task[None] | None = None
    # It reached a limit and has not been stopped and started again since.
    ended_itself: bool = False

    def _check_termination(
        self, round_text: list[str], *, unfinished: bool = False
    ) -> bool:
        """End the creature when a limit is reached; whether it ended.

        Counts one turn, and one of the shared :class:`IterationBudget`.
        ``unfinished`` says that the turn would have gone on after this round.
        """
        checker = self._termination_checker
        if checker is not None:
            checker.record_turn()
        budget = getattr(self, "iteration_budget", None)
        if budget is not None:
            try:
                budget.consume(1)
            except BudgetExhausted as exc:
                reason = f"Iteration budget exhausted ({exc})"
                if checker is not None:
                    checker.force_terminate(reason)
                self._end_itself(reason, {"code": "max_iterations"}, unfinished)
                return True
        if checker is None or not checker.should_terminate("".join(round_text)):
            return False
        parts = checker.reason_parts
        cut_short = unfinished and parts.get("code") != "keyword"
        self._end_itself(checker.reason, parts, cut_short)
        return True

    def _tokens_used_up(self) -> bool:
        """End the creature before another model call once ``max_tokens`` is reached."""
        checker = self._termination_checker
        if checker is None or not checker.tokens_used_up():
            return False
        self._end_itself(checker.reason, checker.reason_parts, cut_short=True)
        return True

    def _end_itself(
        self, reason: str, parts: dict[str, Any], cut_short: bool = False
    ) -> None:
        """Take no more events, and tell every output why.

        A turn that is ``cut_short`` is told as such over the output wires.
        """
        logger.info("Agent terminated", agent_name=self.config.name, reason=reason)
        self._running = False
        self.ended_itself = True
        if cut_short:
            self._turn_stopped = reason
        self.output_router.notify_activity(
            "processing_error",
            f"Stopped: {reason}",
            metadata={
                "error_type": "Stopped",
                "error": reason,
                "stopped": True,
                "creature_ended": True,
                **({"stop_parts": parts} if parts else {}),
            },
        )
        end_input_read(self)

    def _watch_idle(self) -> None:
        """Follow how long the creature waits, when it has an ``idle_timeout``."""
        checker = self._termination_checker
        if checker is not None and checker.config.idle_timeout > 0:
            self._idle_watch = asyncio.create_task(
                self._end_when_idle(checker), name=f"idle_{self.config.name}"
            )

    async def _end_when_idle(self, checker: TerminationChecker) -> None:
        look = min(_LOOK_S, checker.config.idle_timeout / 4)
        while self._running:
            if not self.only_waits():
                checker.record_activity()
            elif checker.idle_too_long():
                self._end_itself(checker.reason, checker.reason_parts)
                self._consumer_resume.set()
                self._event_inbox.wake()
                return
            await asyncio.sleep(look)

    def only_waits(self) -> bool:
        """Whether nothing goes on here and nobody is asked or waited for."""
        compaction = self.compact_manager
        return not (
            self.is_processing
            or not self.settled
            or self.reads_later.will_read
            or self.paused
            or self._restore_hold is not None
            or self.executor.get_running_jobs()
            or self.subagent_manager.get_running_jobs()
            or self.output_router.widgets.has_pending_reply()
            or self.outage.told()
            or (compaction is not None and compaction.is_compacting)
        )
