"""What comes in: the queue of an agent, and which turn takes what of it."""

import asyncio
import time
from collections.abc import Callable, Sequence
from typing import Any

from kohakuterrarium.core.agent.turn.choosing import joining, opening
from kohakuterrarium.core.agent.turn.later import LATER, ReadsLater, is_later
from kohakuterrarium.core.agent.turn.steps.running import RunningTurn
from kohakuterrarium.core.agent.turn.waiting import is_mail
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.given.files import keep_waiting_given
from kohakuterrarium.core.incoming.inbox import (
    EventEnvelope,
    EventInbox,
    TurnOutcome,
    keeps_own_turn,
)
from kohakuterrarium.core.incoming.pending import pending_id_of, stamp_pending_id
from kohakuterrarium.core.loop.host import Loop
from kohakuterrarium.core.recovery.outage import service_back_event
from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.errors import AgentNotRunningError
from kohakuterrarium.modules.output.questions.model import ANSWER_PREFIX
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Fixed cooperative yields let the ends of several jobs that come in one moment
# share a turn, for they reach the queue over several scheduling hops.
_COALESCE_HOPS = 3


def is_fresh_user_input(event: TriggerEvent) -> bool:
    """A user_input that opens a NEW user turn (not a regen/edit rerun,
    whose branch was pre-incremented by its caller)."""
    ctx = event.context or {}
    return event.type == EventType.USER_INPUT and not ctx.get("rerun")


class AgentIntakeMixin:
    """Queue events, and say which of them a turn takes."""

    config: Any
    session_store: Any
    outage: Any
    output_router: Any
    workspace: Any
    loop: Loop
    _running: bool
    _paused: bool

    def _init_intake_state(self) -> None:
        self.running_turn: RunningTurn | None = None
        self._event_inbox = EventInbox()
        self.reads_later = ReadsLater(self._event_inbox, lambda: bool(self._running))
        # When the last turn ended.
        self._turn_ended_at = 0.0

    # ── what comes in ───────────────────────────────────────────────

    async def _process_event(
        self, event: TriggerEvent, *, capture: ReplyCapture | None = None
    ) -> bool:
        """Queue ``event`` and wait for the turn it opens.

        Returns ``True`` when the event opened a turn, ``False`` when it joined
        a running one, waits out a pause, or was not accepted. The WS attach
        path uses ``False`` to leave the terminal frames to the running turn.

        ``capture`` receives the text of the turn this event opens or folds
        into, plus the completion turns of jobs those turns dispatch.
        """
        turn_end = self.post_event(event, capture=capture)
        if turn_end is None:
            return False
        outcome = await turn_end
        if outcome.status == "rejected":
            self._close_reply_capture(capture)
        return outcome.was_primary

    def post_event(
        self, event: TriggerEvent, *, capture: ReplyCapture | None = None
    ) -> "asyncio.Future[TurnOutcome] | None":
        """Put ``event`` on the queue before returning.

        The running turn takes it at its next round boundary, an idle agent
        wakes for it. The returned future resolves when the turn that took the
        event has ended; ``None`` means that nobody can wait for it: it joins the
        running turn, waits out a pause, or was not accepted.

        Raises:
            AgentNotRunningError: a user input for a strict agent that is stopped.
        """
        ctx = event.context or {}
        if not self._running:
            # A stopped agent must not report a dropped event as accepted.
            if event.type == EventType.USER_INPUT and self._strict:
                raise AgentNotRunningError(
                    f"Agent {self.config.name!r} is not running — "
                    "start() it before injecting input"
                )
            logger.debug("Dropping event, agent stopped", event_type=event.type)
            return None

        # A caller that waits for its turn is turned away instead of being
        # held for the length of the pause.
        if self._paused and (ctx.get("rerun") or ctx.get("await_turn")):
            logger.info("Rejecting ingress while paused", event_type=event.type)
            return None

        turn = self.running_turn
        joins = turn is not None and turn.is_open and not keeps_own_turn(event)
        env = EventEnvelope(event, capture=capture)
        if ctx.get(LATER) or joins or self._paused:
            stamp_pending_id(event)
        else:
            env.future = asyncio.get_running_loop().create_future()
        if not ctx.get(LATER):
            self._await_turn(capture)
            if joins and isinstance(capture, ReplyCapture):
                self._hear(turn, capture)
        self._put_in_inbox(env)
        return env.future

    def _put_in_inbox(self, env: EventEnvelope) -> None:
        """Queue an event; a word of the user ends the waiting for a model's service."""
        event = env.event
        by_user = event.type == EventType.USER_INPUT
        if is_later(event):
            self.reads_later.hold(env)
        elif (event.context or {}).get("insert_front"):
            self._event_inbox.put_in_front(env)
        else:
            if by_user and keeps_own_turn(event):
                self._tell_service_back()
            self._event_inbox.put(env)
            if self._goes_first and pending_id_of(event) == self._goes_first:
                self.interrupt(send_now=self._goes_first)
        if is_mail(event):
            self._keep_mail()
        if by_user:
            self.outage.user_spoke()

    def _tell_service_back(self) -> None:
        """Have the model read that its answer broke off, if it is about to go on."""
        turn = self.running_turn
        if turn is not None and turn.half_answer and self.loop.waits_for_model:
            self._have_read(service_back_event())

    def _have_read(self, event: TriggerEvent) -> None:
        """Have the running turn read ``event`` with its next request."""
        self._event_inbox.put(EventEnvelope(event, internal=True))

    # ── what waits ──────────────────────────────────────────────────

    @property
    def has_pending_mid_turn_inputs(self) -> bool:
        """Whether an event waits for a turn."""
        return bool(self._event_inbox)

    def holds_event_type(self, prefix: str) -> bool:
        """Whether the running turn or the queue has an event type starting with ``prefix``."""
        taken = self.running_turn.events if self.running_turn is not None else ()
        return any(event.type.startswith(prefix) for event in taken) or (
            self._event_inbox.has_event(lambda event: event.type.startswith(prefix))
        )

    @property
    def turn_inputs(self) -> tuple[TriggerEvent, ...]:
        """The fresh user inputs the running turn has claimed, oldest first.

        An input folded mid-turn is listed from the moment it is claimed, even
        if it turns out empty. Withdrawn envelopes and reruns are left out.
        ``()`` when no turn is running."""
        return tuple(
            env.event
            for env in (self.running_turn.run if self.running_turn else ())
            if not env.withdrawn and is_fresh_user_input(env.event)
        )

    @property
    def turn_input_ids(self) -> tuple[str, ...]:
        """Pending ids of :attr:`turn_inputs`, without those that have no string id."""
        ids = map(pending_id_of, self.turn_inputs)
        return tuple(pid for pid in ids if isinstance(pid, str) and pid)

    def edit_pending(self, pending_id: str, content: Any) -> bool:
        """Rewrite a queued message before a turn takes it; ``False`` once one has."""
        edited = self._event_inbox.edit(pending_id, content)
        if edited:
            self.queue_changed()
        return edited

    def cancel_pending(self, pending_id: str) -> bool:
        """Drop a queued or unsent message, ``False`` once a turn has it."""
        dropped = self.take_unsent(pending_id) is not None or self._drop_queued(
            lambda event: pending_id_of(event) == pending_id
        )
        if dropped and pending_id.startswith(ANSWER_PREFIX):
            self.output_router.widgets.questions.taken_back(pending_id)
        return dropped

    def withdraw_queued(self, correlation_id: str) -> bool:
        """Drop a queued event by its correlation id; ``False`` once a turn has it."""
        return self._drop_queued(
            lambda event: (event.context or {}).get("correlation_id") == correlation_id
        )

    def _drop_queued(self, pred: Callable[[TriggerEvent], bool]) -> bool:
        """Drop the queued events matching ``pred`` and tell who waits for them."""
        dropped = self._event_inbox.remove_where(pred)
        for env in dropped:
            self._close_reply_capture(env.capture)
        return bool(dropped)

    def _turn_all_away(self) -> None:
        """Take nothing more in: who waits hears that no turn takes what they said."""
        self._event_inbox.close()
        self._close_all_reply_captures()

    # ── which turn takes it ─────────────────────────────────────────

    async def before_choice(self, at: str) -> None:
        """Let what comes in one moment come together, keep the files that were given,
        and move to another folder first when somebody asked for that."""
        if at != "end" and not (at == "idle" and self._follows_at_once()):
            for _ in range(_COALESCE_HOPS):
                await asyncio.sleep(0)
        await self._keep_waiting_given()
        passed = None
        while (
            at == "idle"
            and (boundary := self._move_boundary()) is not None
            and boundary is not passed
        ):
            self._schedule_waiting()
            await boundary()
            passed = boundary

    def choose_events(
        self, at: str, offered: list[EventEnvelope]
    ) -> list[EventEnvelope]:
        """What a turn takes now, ``at`` its beginning or a boundary of it."""
        offered = sorted(offered, key=lambda env: env.number)
        if at == "idle":
            waiting = [env for env in offered if not env.internal]
            run = opening(waiting, queued_before=self._move_asked_at())
            if run:
                self._open_turn(run)
            return run
        if at == "end":
            # It ends here unless another message joins it.
            self.running_turn.answered = len(self.running_turn.run)
        own = [env for env in offered if env.internal]
        claimed = [*own, *self._claim(offered, ending=at == "end" and not own)]
        self._join_claimed(claimed)
        return claimed

    def _follows_at_once(self) -> bool:
        """Whether the oldest event waited for the end of the last turn, to have one
        of its own."""
        first = next((e for e in self._event_inbox.envelopes() if not e.aside), None)
        if first is None or not (first.alone or keeps_own_turn(first.event)):
            return False
        return first.queued_at < self._turn_ended_at

    def _claim(
        self, waiting: Sequence[EventEnvelope], *, ending: bool = False
    ) -> list[EventEnvelope]:
        """What of ``waiting`` may join the running turn now.

        Nothing joins the startup turn, a turn that is being stopped, one of a creature
        that has ended, or one that makes way for a message that opens the next alone;
        what arrived after a workspace move was asked for belongs to the new workspace
        and waits for it, and what waited before a rerun was asked for is answered after
        the rerun. What was set aside does not keep a turn going that is ``ending``.
        """
        turn = self.running_turn
        if not turn.is_open or turn.stopping or not self._running:
            return []
        if any(env.alone for env in waiting):
            return []
        return joining(
            [env for env in waiting if not env.internal],
            queued_before=self._move_asked_at(),
            after=turn.rerun_number,
            aside_alone=not ending,
        )

    def _move_boundary(self) -> Any:
        return getattr(getattr(self, "workspace", None), "move_boundary", None)

    def _move_asked_at(self) -> float | None:
        return getattr(getattr(self, "workspace", None), "move_requested_at", None)

    async def _keep_waiting_given(self) -> None:
        await keep_waiting_given(self._event_inbox, self.session_store)

    def _note_turn_ended(self) -> None:
        self._turn_ended_at = time.monotonic()


__all__ = ["AgentIntakeMixin", "is_fresh_user_input"]
