"""The end of a turn, told to everybody who waits for it."""

from kohakuterrarium.core.agent.turn.own_chat import answered_in_own_chat
from kohakuterrarium.core.agent.turn.steps.running import RunningTurn, TurnEnding
from kohakuterrarium.core.compact.idle.watch import IdleCompaction
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.incoming.inbox import EventEnvelope
from kohakuterrarium.core.incoming.startup_output import output_turn
from kohakuterrarium.llm.cost import cost_fields
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class AgentClosingMixin:
    """End a turn, however it went."""

    idle_compaction: IdleCompaction
    running_turn: RunningTurn | None

    async def end_turn(self, how: str) -> None:
        """Tell of the end while the turn is still there: a stop makes way behind it."""
        turn = self.running_turn
        turn.how, primary = how, turn.primary
        with turn.waits.inside():
            if how == "stopped" or turn.stopping:
                self._note_stopped(turn)
                self._tell_interrupted()
            if self._turn_stopped:
                primary.context["turn_stopped"] = self._turn_stopped
            try:
                await self._finalize_processing(primary, turn.ending())
            except Exception as exc:
                logger.error("The end of a turn broke", exc_info=True)
                if turn.broke is None:
                    turn.broke = exc
                    self._tell_fault(exc)

    def _note_stopped(self, turn: RunningTurn) -> None:
        """Keep that the user stopped the turn, unless nobody waited for it any more or
        the creature itself ends."""
        turn.stopping = True
        if self._running and not any(env.withdrawn for env in turn.run):
            turn.primary.context["interrupted_by_user"] = True

    def turn_began(self) -> None:
        """The first messages stand in the conversation."""

    def let_go_of_turn(self, how: str) -> None:
        """Let go of the turn, and tell those who waited for it."""
        turn, self.running_turn = self.running_turn, None
        turn.waits.close()
        self._startup_output.end_turn()
        self._detach_captures(turn)
        for env in self.loop.waiting:
            # What a stop has put back waits for the next turn.
            env.taken = False
            if env.internal:
                self._event_inbox.drop([env], "ok")
            elif env in turn.run:
                turn.run.remove(env)
                self._await_turn(env.capture)
        self._keep_mail()
        self._note_turn_ended()
        if self.controller.is_ephemeral:
            self.controller.flush()
        if turn.broke is not None:
            self._record_rerun_execution_error(turn.primary, turn.broke)
        turn.over.set_result(None)
        self._resolve_run(turn)
        if not self._running:
            self._turn_all_away()

    def _give_turn_up(self) -> None:
        """Tell those who wait for the running turn that nobody sees it to its end."""
        turn = self.running_turn
        if turn is None or turn.over.done():
            return
        turn.stopping = True
        turn.waits.close()
        self._detach_captures(turn)
        turn.over.set_result(None)
        self._resolve_run(turn)
        self._schedule_waiting()

    def _resolve_run(self, turn: RunningTurn) -> None:
        """Resolve the future of every event of the turn; the first one opened it."""
        status = "interrupted" if turn.stopping else "ok"
        if turn.broke is not None:
            status = "error"
        for at, env in enumerate(turn.run):
            env.resolve(
                status,
                was_primary=at == 0,
                interrupted_by_user=bool(
                    turn.primary.context.get("interrupted_by_user")
                ),
                stopped="" if self.ended_itself else self._turn_stopped,
            )
            if turn.broke is not None:
                self._close_reply_capture(env.capture)

    def event_settled(self, env: EventEnvelope, how: str) -> None:
        """An event that no turn has any more: a stop drops the wakes of a Drive, which
        its dispatcher then gives to the user."""
        if how == "stopped":
            env.resolve("interrupted", interrupted_by_user=True)

    async def _finalize_processing(
        self, event: TriggerEvent, ending: TurnEnding
    ) -> None:
        """Tell everybody who waits for it that the turn ``event`` opened is over.

        The same for every turn, however it ended. A step that breaks keeps none of
        the later ones from being taken; the first fault is raised after the last.
        """
        fault = None
        for step in (
            self._tell_outcome,
            self._tell_plugins,
            # A turn that is over in the session file has reached its receivers.
            self._emit_output_wiring,
            self._tell_rest,
            self._tell_end,
            self._clear_up,
        ):
            try:
                await step(event, ending)
            except Exception as exc:
                fault = fault or exc
        if fault is not None:
            raise fault

    async def _tell_outcome(self, event: TriggerEvent, ending: TurnEnding) -> None:
        """Show what the turn said and what it used."""
        await self._flush_output()

        # Channel-triggered event notification
        trigger_channel = event.context.get("channel") if event.context else None
        trigger_sender = event.context.get("sender") if event.context else None
        round_output = ending.said.strip()
        answered = []
        if "".join(self._last_turn_text).strip() and not ending.stopped:
            answered = answered_in_own_chat(self)
        if round_output and ((trigger_channel and trigger_sender) or answered):
            self.output_router.notify_activity(
                "processing_complete",
                f"Processed message from {trigger_channel or 'a channel'}",
                metadata={
                    "trigger_channel": trigger_channel or "",
                    "trigger_sender": trigger_sender or "",
                    "output_preview": round_output[:500],
                    "answered": answered,
                },
            )

        # Emit usage before processing_end so readers can bind it to this turn.
        accum = getattr(self, "_turn_usage_accum", None)
        if isinstance(accum, dict) and any(accum.values()):
            turn_index, _, _ = output_turn(self)
            turn_usage = {
                "turn_index": turn_index,
                "prompt_tokens": accum.get("prompt_tokens", 0),
                "completion_tokens": accum.get("completion_tokens", 0),
                "cached_tokens": accum.get("cached_tokens", 0),
                "total_tokens": accum.get("total_tokens", 0),
            }
            if "reasoning_tokens" in accum:
                turn_usage["reasoning_tokens"] = accum["reasoning_tokens"]
            turn_usage.update(cost_fields(accum))
            self.output_router.notify_activity(
                "turn_token_usage",
                (
                    f"turn {turn_index}: "
                    f"{accum.get('prompt_tokens', 0)} in, "
                    f"{accum.get('completion_tokens', 0)} out"
                ),
                metadata=turn_usage,
            )

    async def _tell_plugins(self, event: TriggerEvent, ending: TurnEnding) -> None:
        """Tell the plugins that the turn is over."""
        if self.plugins is not None:
            await self.plugins.notify(
                "on_turn_end",
                event=event,
                interrupted=bool(event.context.get("interrupted_by_user")),
            )

    async def _tell_end(self, event: TriggerEvent, ending: TurnEnding) -> None:
        """Tell the outputs that the turn is over, and with it whether another follows."""
        if self.running_turn is not None:
            self.running_turn.told = True
        self._tells_end = True
        told = self.work_told()
        try:
            await self.output_router.emit(OutputEvent(type="processing_end"))
            self._work_shown = told["work_at"]
        finally:
            self._tells_end = False
            self._schedule_waiting()

    async def _clear_up(self, event: TriggerEvent, ending: TurnEnding) -> None:
        """Clear up behind the turn."""
        self.output_router.clear_all()
        if not self.controller.is_ephemeral:
            self._compact_if_due()
        self.idle_compaction.turn_ended()


__all__ = ["AgentClosingMixin"]
