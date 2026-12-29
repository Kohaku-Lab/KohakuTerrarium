"""The turns of a creature: everything its loop asks of it, and whether a turn runs."""

import asyncio
import time
from typing import Any

from kohakuterrarium.core.agent.restore_hold import RestoreHold
from kohakuterrarium.core.agent.tools.dispatch import STOP_WAIT_S, AgentToolsMixin
from kohakuterrarium.core.agent.turn.steps.captures import AgentCapturesMixin
from kohakuterrarium.core.agent.turn.steps.closing import AgentClosingMixin
from kohakuterrarium.core.agent.turn.intake import AgentIntakeMixin
from kohakuterrarium.core.agent.turn.mid_turn import AgentMidTurnMixin
from kohakuterrarium.core.agent.turn.steps.opening import AgentOpeningMixin
from kohakuterrarium.core.agent.turn.output_wiring import AgentOutputWiringMixin
from kohakuterrarium.core.agent.turn.steps.rounds import AgentRoundsMixin
from kohakuterrarium.core.agent.turn.steps.running import RunningTurn
from kohakuterrarium.core.controller.command_answers import CommandAnswers
from kohakuterrarium.core.incoming.startup_output import StartupOutput
from kohakuterrarium.core.loop.host import Loop
from kohakuterrarium.core.recovery.outage import OutageDesk
from kohakuterrarium.core.recovery.silence import SilenceDesk
from kohakuterrarium.core.trigger_manager import TriggerManager
from kohakuterrarium.errors import ConflictError, HistoryMutationConflictError
from kohakuterrarium.modules.output.router.turn import OUTAGE_ACTIVITY, SILENCE_ACTIVITY
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.work_clock import WaitGroup

logger = get_logger(__name__)

# Why no turn opens, besides that nothing waits.
NOT_STARTED, PAUSED, RESTORING = "not started", "paused", "restoring"
# The line to the place it works at is being opened.
REACHING = "reaching its place"


class AgentCourseMixin(
    AgentIntakeMixin,
    AgentCapturesMixin,
    AgentOpeningMixin,
    AgentMidTurnMixin,
    AgentRoundsMixin,
    AgentClosingMixin,
    AgentToolsMixin,
    AgentOutputWiringMixin,
):
    """What a creature does in a turn; its :class:`Loop` says when."""

    def _init_event_state(self) -> None:
        self._running = False
        # Whether its modules were ready once.
        self.has_started = False
        # The loop of asyncio that it runs in.
        self._event_loop: asyncio.AbstractEventLoop | None = None
        # New turns wait; the runtime stays live.
        self._paused = False
        self._shutdown_event = asyncio.Event()
        # Set once the startup trigger's awaited turn has settled inside
        # ``_drive_input`` (or immediately when no startup trigger is
        # configured). The Terrarium restoration barrier waits on this so
        # Drive reconciliation never runs against an un-settled creature.
        self._startup_settled = asyncio.Event()
        # The input's ``get_input()`` call that is being waited for.
        self._input_read: Any = None
        self._startup_output = StartupOutput()
        self._command_answers = CommandAnswers()
        self._init_calls_state()
        self._init_captures_state()
        self._init_intake_state()
        # Paused while the running turn waits for a person.
        self._turn_waits = WaitGroup()
        self.outage = OutageDesk(self.config.outage, self._tell_outage)
        self.silence = SilenceDesk(self._tell_silence, lambda: self.outage.clock)
        # Set while the agent starts before its saved session is attached.
        self._restore_hold: RestoreHold | None = None
        # Held while an input makes another branch the live one; later inputs
        # with a branch of their own wait here.
        self._branch_send_lock = asyncio.Lock()
        # Whether it worked when last asked, and the number of that change. It begins
        # with the clock, so that it grows over a restart too.
        self._worked = False
        self._work_at = time.time_ns() // 1_000_000
        # The number that the outputs know, and whether the end of a turn is being told.
        self._work_shown = self._work_at
        self._tells_end = False
        # Set when a turn begins or ends and when awaited work changes.
        self._settle_wake = asyncio.Event()
        self.trigger_manager = TriggerManager(
            self._process_event,
            post_event=self.post_event,
            running_turn=lambda: self.running_turn and self.running_turn.over,
        )
        self.trigger_manager.set_host_agent(self)
        self._init_waiting_state()

    def _init_loop(self) -> None:
        """Have the conversation of the controller go on in turns, from the start on."""
        self.loop = Loop(
            self, self.controller.conversation, choose=True, patience=STOP_WAIT_S
        )
        self.loop.hold(NOT_STARTED)
        self.controller.loop = self.loop
        self._event_inbox.use(self.loop)

    # ── whether a turn runs ─────────────────────────────────────────

    @property
    def in_turn(self) -> bool:
        """Whether a turn runs or is being opened."""
        return self.loop.in_turn

    @property
    def is_processing(self) -> bool:
        """Whether a turn runs, is being opened, or something waits for one."""
        return self.in_turn or bool(self._event_inbox)

    @property
    def works(self) -> bool:
        """Whether a turn runs whose end was not told, or one opens at once."""
        turn = self.running_turn
        if turn is None and self.in_turn:
            return True
        if turn is not None and not (turn.told or turn.over.done()):
            return True
        waits = any(not (env.aside or env.internal) for env in self.loop.waiting)
        return waits and not self.loop.is_held

    def work_told(self) -> dict[str, Any]:
        """Whether it works, as ``processing``, and ``work_at``: a number that grows with
        every change of that, so that of two answers the later one is known."""
        works = self.works
        if works != self._worked:
            self._worked = works
            self._work_at += 1
        return {"processing": works, "work_at": self._work_at}

    def _tell_work(self) -> None:
        """Tell the outputs when it began or stopped to work since they heard of it."""
        told = self.work_told()
        if self._tells_end or told["work_at"] == self._work_shown:
            return
        self._work_shown = told["work_at"]
        self.output_router.tell_work(told)

    async def turn_ended(self, turn: RunningTurn, *, timeout: float = 10.0) -> None:
        """Wait until ``turn`` is over; it goes on when that takes too long.

        Raises:
            ConflictError: the turn itself waits for that.
            HistoryMutationConflictError: it is not over after ``timeout`` seconds.
        """
        if turn.over.done():
            return
        if self.loop.is_current:
            raise ConflictError(
                "Cannot wait for the current turn from its own callback"
            )
        try:
            await asyncio.wait_for(asyncio.shield(turn.over), timeout=timeout)
        except asyncio.TimeoutError as exc:
            raise HistoryMutationConflictError(
                "The previous turn is still finishing; retry after it stops",
                code="turn_finishing",
            ) from exc

    def queue_changed(self) -> None:
        """Show what waits now, and have those look again who wait for the creature."""
        self._schedule_waiting()
        self._settle_wake.set()
        self.reads_later.look()

    def _tell_outage(self, told: dict[str, Any] | None) -> None:
        """Show that the creature waits for a model's service, or no longer does."""
        self.output_router.notify_activity(OUTAGE_ACTIVITY, "", {"outage": told})

    def _tell_silence(self, told: list[dict[str, Any]]) -> None:
        """Show which requests a model's service has taken and not begun to answer."""
        self.output_router.notify_activity(SILENCE_ACTIVITY, "", {"silence": told})


__all__ = ["NOT_STARTED", "PAUSED", "REACHING", "RESTORING", "AgentCourseMixin"]
