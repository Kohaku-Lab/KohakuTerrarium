"""What stands around the core of one agent: it carries what the core wants to the agent.

The core (``karyo.creature.core``) decides what happens next in a turn and has no clock,
no task and no input or output. How the two play together is told in ``README.md``.
"""

import asyncio
import contextvars
from collections import deque
from collections.abc import Coroutine
from dataclasses import dataclass
from typing import Any, Protocol

import karyo.creature.core as core
from karyo.creature import Line

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.jobs.ending import Ending
from kohakuterrarium.core.loop.calls import ModelCall
from kohakuterrarium.llm.message import Message
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class Heard:
    """What a turn takes in: events, ends of calls written in the text, calls that go on.

    ``opening``: the turn begins with it. ``busy``: the model had something to do besides.
    ``cut`` are the events that a stop left without an answer.
    """

    events: list[Any]
    ended: list[ModelCall]
    moved: list[ModelCall]
    opening: bool
    busy: bool
    cut: list[Any]


@dataclass(frozen=True)
class Written:
    """The messages for what a turn has taken in, and what else it took along."""

    messages: list[Message]
    also: list[Any]


class Request:
    """One request to the model; what is said about it once it is over counts no more."""

    def __init__(self, loop: "Loop", number: int) -> None:
        self._loop = loop
        self.number = number

    def said(self, piece: str) -> None:
        """The next piece of the answer."""
        self._loop.said(self.number, piece)

    def called(self, call: ModelCall, arguments: Any = None) -> None:
        """The model wrote ``call``, which has been started."""
        run = core.Run(call.name, call, background=call.background, notify=False)
        wrote = core.ToolCall(call.call_id, call.name, arguments)
        self._loop.step(core.ModelCalled(self.number, wrote, run))

    def done(self, answer: Message | None) -> None:
        """The answer is whole; what is read with its calls has been queued before."""
        self._loop.answered(self.number)
        self._loop.step(core.ModelDone(self.number, answer))

    def failed(self, answer: Message | None, *, may_pass: bool = False) -> None:
        """The request broke off, and ``answer`` stays of it. ``may_pass``: ask the agent
        to wait for the service."""
        self._loop.answered(self.number)
        self._loop.step(core.ModelFailed(self.number, may_pass, answer))

    def not_asked(self) -> None:
        """The turn ends here, without a request."""
        self._loop.answered(self.number)
        self._loop.step(core.ModelNotAsked(self.number, "ok"))


class LoopAgent(Protocol):
    """What the loop asks of its agent, a creature or a sub-agent."""

    async def before_choice(self, at: str) -> None:
        """Do what has to be done before a turn takes something ``at`` this moment:
        ``idle``, ``running``, ``calls`` or ``end``."""

    def choose_events(self, at: str, offered: list[Any]) -> list[Any]:
        """Which of ``offered`` a turn takes now."""

    async def write_messages(self, heard: Heard) -> Written:
        """The messages for what the turn takes in. It never raises."""

    async def ask_model(self, request: Request) -> None:
        """Send the conversation, and tell ``request`` what comes of it."""

    async def wait_for_service(self) -> str:
        """Wait for the service: ``time``, ``new_model`` or ``gave_up`` ended it."""

    async def end_turn(self, how: str) -> None:
        """Do what belongs to the end of a turn that ends ``ok``, ``stopped`` or ``failed``."""

    def stop_asking(self, task: "asyncio.Task[None]") -> None:
        """Have ``task`` end, which asks the model or waits for its service."""

    def stop_call(self, call: ModelCall) -> None:
        """Have ``call`` end."""

    def call_ended(self, call: ModelCall, goes_on: bool) -> Message | None:
        """Tell of the end of ``call``, and give what the model reads of it.

        ``goes_on``: it was stopped and has not ended."""

    def call_moved(self, call: ModelCall, still_blocks: bool) -> None:
        """The turn waits for ``call`` no longer."""

    def told_running(self, call: ModelCall) -> Message | None:
        """What the model reads of a call that goes on in the background."""

    def stopped_answer(self, text: str, call_ids: list[str]) -> Message | None:
        """What stays of an answer that was cut short; None when that is nothing."""

    def turn_began(self) -> None: ...

    def let_go_of_turn(self, how: str) -> None: ...

    def event_settled(self, event: Any, how: str) -> None:
        """Nobody works on ``event`` any more."""

    def queue_changed(self) -> None:
        """Something else waits than before, or a turn has begun or ended."""


class Loop:
    """The course of one agent: its queue, its turns, its calls and its conversation."""

    def __init__(
        self,
        agent: LoopAgent,
        conversation: Conversation,
        *,
        choose: bool = False,
        moves_on_message: bool = True,
        patience: float | None = None,
    ) -> None:
        """``choose``: the agent is asked what a turn takes. ``moves_on_message``: words of a
        person send the calls that run to the background. ``patience``: seconds that a
        stopped call has to end, None for any."""
        self._agent = agent
        self._patience = patience
        self._options = {"choose": choose, "background_on_message": moves_on_message}
        self._left: deque[Any] = deque()
        self._carries = False
        # The task that works for the running turn, and what it does.
        self._work: asyncio.Task[None] | None = None
        self._working_on: tuple[str, int] = ("", 0)
        # The last word that was asked for on what opens a turn.
        self._first_choice = -1
        self._tasks: set[asyncio.Task[None]] = set()
        # The calls that run; those that went to the background, and those written in the
        # text that have ended, until the model is told.
        self._calls: dict[int, ModelCall] = {}
        self._moved: dict[int, ModelCall] = {}
        self._ended: dict[int, ModelCall] = {}
        # Whether the next words open a turn.
        self._opens = True
        self._request = 0
        # Set while no request is under way.
        self._answered = asyncio.Event()
        self._answered.set()
        self._idle = asyncio.Event()
        self._idle.set()
        self._holds: set[str] = set()
        # While it is, nobody takes an event.
        self._keeps_clear = False
        self._waiting: list[Any] = []
        # Tasks are made in this context, whoever is in the way when they begin.
        self._context: contextvars.Context | None = None
        self.conversation = conversation
        self.renew()

    def renew(self) -> None:
        """Begin anew, with the conversation as it stands and nothing that waits or runs."""
        self.conversation.leave_loop()
        self._core = core.Core(compose=True, wrap_up=True, wait=True, **self._options)
        self._left.clear()
        for known in (self._calls, self._moved, self._ended):
            known.clear()
        self._opens, self._keeps_clear = True, False
        self._answered.set()
        self.join(self.conversation)
        if self._holds:
            self.step(core.PauseTurns())

    # ── the conversation ────────────────────────────────────────────

    def join(self, conversation: Conversation) -> None:
        """Go on with ``conversation``, which changes with the loop from now on."""
        if conversation is not self.conversation:
            self.conversation.leave_loop()
        self.conversation = conversation
        self._core.step(
            core.SwitchLine(conversation.line, any_origin=True, keep_turn=True)
        )
        conversation.join_loop(self)

    @property
    def line(self) -> Line:
        return self._core.line

    def switch(self, line: Line) -> None:
        """Go on with ``line``; the running turn does too, and so do its calls when the
        line still waits for them."""
        stays = not self._calls or line.open_calls == self.line.open_calls
        self._take_in(core.SwitchLine(line, any_origin=True, keep_turn=stays))

    # ── what is there ───────────────────────────────────────────────

    @property
    def in_turn(self) -> bool:
        """Whether a turn runs or one is being opened."""
        return self._core.in_turn

    @property
    def waiting(self) -> list[Any]:
        """The events that no turn has taken, oldest first."""
        return self._core.waiting_events

    @property
    def asks(self) -> bool:
        """Whether a request to the model is under way."""
        return not self._answered.is_set()

    @property
    def waits_for_model(self) -> bool:
        """Whether the turn waits until the service of the model is there again."""
        return self._working_on[0] == "wait" and not self._work.done()

    @property
    def calls(self) -> list[ModelCall]:
        """The calls that run, those of the background too."""
        return list(self._calls.values())

    @property
    def holds(self) -> frozenset[str]:
        """Why no turn opens."""
        return frozenset(self._holds)

    @property
    def is_held(self) -> bool:
        """Whether something keeps turns from opening."""
        return bool(self._holds)

    @property
    def keeps_clear(self) -> bool:
        return self._keeps_clear

    @property
    def work(self) -> "asyncio.Task[None] | None":
        """The task that works for the running turn, or worked last."""
        return self._work

    @property
    def is_current(self) -> bool:
        """Whether the present task works for the running turn."""
        return self._work is not None and asyncio.current_task() is self._work

    async def until_idle(self) -> None:
        """Wait until no turn runs."""
        await self._idle.wait()

    async def until_quiet(self) -> None:
        """Wait until no turn runs and the end of every call has been told, also of
        those that a stop has left behind."""
        while self.in_turn or self._calls:
            await self._idle.wait()
            if ends := {call.follower for call in self._calls.values()}:
                await asyncio.wait(ends)

    def keep_way_clear(self, clear: bool) -> None:
        """While it is ``clear`` no turn takes an event, not even the running one."""
        if clear != self._keeps_clear:
            self._keeps_clear = clear
            self.step(core.HoldEvents() if clear else core.ReleaseEvents())

    def open_none(self) -> None:
        """Get no longer ready for a turn that has not begun; its events wait on."""
        if self._working_on != ("ticket", self._first_choice) or self._work.done():
            return
        self._working_on = "", 0
        self._work.cancel()
        self.step(core.EventsChosen(self._first_choice, []))

    # ── what happens ────────────────────────────────────────────────

    def open(self) -> None:
        """Take the present context for the tasks of the loop."""
        self._context = contextvars.copy_context()

    def hold(self, why: str) -> None:
        """Open no turn until :meth:`let_go` was called for the same reason."""
        if not self._holds:
            self.step(core.PauseTurns())
        self._holds.add(why)

    def let_go(self, why: str) -> None:
        if why in self._holds:
            self._holds.discard(why)
            if not self._holds:
                self.step(core.ResumeTurns())

    def step(self, *inputs: Any) -> None:
        """All of this has happened, in one moment. What follows is carried out in order."""
        if self.conversation.sealed:
            logger.debug("Nothing is taken in after a stop that left work behind")
            return
        self._take_in(*inputs)

    def _take_in(self, *inputs: Any) -> None:
        self._left.extend(self._core.step(*inputs))
        begins, self._carries = not self._carries, True
        try:
            self.conversation.follow(self._agent.stopped_answer)
            while begins and self._left:
                want = self._left.popleft()
                try:
                    self._carry_out(want)
                except Exception:
                    what = type(want).__name__
                    logger.error("Not carried out", want=what, exc_info=True)
        finally:
            self._carries = not begins
        if begins:
            self._look()

    def said(self, request: int, piece: str) -> None:
        """A piece of an answer, after which the core never wants anything."""
        self._core.step(core.ModelSaid(request, piece))

    def answered(self, request: int) -> None:
        """This request is over, and what its calls ended with may be told."""
        if request == self._request:
            self._answered.set()

    def _look(self) -> None:
        """Tell who waits for it that the queue or the turn is another now."""
        known = self._waiting, self._idle.is_set()
        self._waiting = self.waiting
        (self._idle.clear if self.in_turn else self._idle.set)()
        if known != (self._waiting, self._idle.is_set()):
            self._agent.queue_changed()

    # ── what the core wants ─────────────────────────────────────────

    def _carry_out(self, want: Any) -> None:
        match want:
            case core.ChooseEvents():
                if want.at == "idle":
                    self._first_choice = want.ticket
                self._begin("ticket", want.ticket, self._choose(want))
            case core.ComposeMessages():
                self._begin("ticket", want.ticket, self._write(want))
            case core.AskModel():
                self._request = want.request
                self._answered.clear()
                self._begin("request", want.request, self._ask(want.request))
            case core.WaitForModel():
                self._begin("wait", want.request, self._wait(want.request))
            case core.WrapUpTurn():
                self._begin("ticket", want.ticket, self._end(want))
            case core.CallTool():
                call = want.run.args
                call.number, call.request = want.call, self._request
                self._calls[want.call] = call
                if call.background:
                    self._moved[want.call] = call
                call.follower = self._spawn(self._follow(call))
            case core.Cancel(call=int(number)):
                if (call := self._calls.get(number)) is not None:
                    call.stopped_with_turn = True
                    call.stop()
                    self._agent.stop_call(call)
            case core.Cancel(request=request, wait=wait):
                kind = ("request", request) if request is not None else ("wait", wait)
                if self._working_on == kind and not self._work.done():
                    self._agent.stop_asking(self._work)
            case core.CallInBackground():
                if (call := self._calls.get(want.call)) is not None:
                    call.background = call.was_moved = True
                    self._moved[want.call] = call
                    self._agent.call_moved(call, want.still_blocks)
            case core.TurnBegan():
                self._opens = False
                self._agent.turn_began()
            case core.TurnOver():
                self._opens = True
                self._moved.clear()
                self._ended.clear()
                self._agent.let_go_of_turn(want.how)
            case core.EventSettled():
                self._agent.event_settled(want.tag, want.how)

    def _begin(self, kind: str, number: int, work: Coroutine[Any, Any, None]) -> None:
        """Work for the running turn, once what worked before is over."""
        self._work = self._spawn(self._behind(self._work, work))
        # One that is stopped before it began has never been awaited.
        self._work.add_done_callback(lambda _: work.close())
        self._working_on = kind, number

    async def _behind(
        self, before: "asyncio.Task[None] | None", work: Coroutine[Any, Any, None]
    ) -> None:
        if before is not None and not before.done():
            await asyncio.wait({before})
        await work

    def _spawn(self, work: Coroutine[Any, Any, None]) -> "asyncio.Task[None]":
        if self._context is None:
            self.open()
        task = self._context.copy().run(asyncio.create_task, work)
        self._tasks.add(task)
        task.add_done_callback(self._is_over)
        return task

    def _is_over(self, task: "asyncio.Task[None]") -> None:
        self._tasks.discard(task)
        if task.cancelled() and task is self._work:
            if self._working_on[0] in ("request", "wait"):
                # Not the loop ended it: a stop has other work to do by now.
                self.step(core.StopTurn())
        elif not task.cancelled() and (fault := task.exception()) is not None:
            logger.error("Work for a turn broke", error=str(fault), exc_info=fault)

    async def _choose(self, want: Any) -> None:
        try:
            await self._agent.before_choice(want.at)
        except Exception:
            logger.error("Something broke before a turn", exc_info=True)
        if self._working_on != ("ticket", want.ticket):
            return
        numbers = {id(one.tag): one.event for one in want.events}
        now = self.waiting
        waiting = [env for env in now if id(env) in numbers]
        # What came while the agent got ready is offered with the others then.
        is_behind = want.at == "idle" and len(waiting) < len(now)
        closed = self._keeps_clear or (want.at == "idle" and self.is_held) or is_behind
        try:
            taken = [] if closed else self._agent.choose_events(want.at, waiting)
        except Exception:
            logger.error("Nobody chose what the turn takes", exc_info=True)
            taken = waiting
        self.step(core.EventsChosen(want.ticket, [numbers[id(one)] for one in taken]))

    async def _write(self, want: Any) -> None:
        heard = Heard(
            events=[one.tag for one in want.events if one.call is None],
            ended=[self._ended.pop(one.call) for one in want.events if one.call],
            moved=[self._moved.pop(number) for number in want.now_in_background],
            opening=self._opens,
            busy=want.busy,
            cut=list(want.cut_requests),
        )
        # What the model reads of the calls stands before what others said.
        told = [self._agent.told_running(call) for call in heard.moved]
        try:
            written = await self._agent.write_messages(heard)
        except Exception:
            logger.error("The messages of a turn broke", exc_info=True)
            written = Written([], [])
            self.step(core.StopTurn())
        self.step(
            core.MessagesComposed(
                want.ticket,
                written.messages,
                [one or "" for one in told],
                drop_events=not written.messages,
                also=written.also,
                ask_anyway=heard.opening,
            )
        )

    async def _ask(self, number: int) -> None:
        try:
            await self._agent.ask_model(Request(self, number))
        except Exception:
            logger.error("A request broke", exc_info=True)
            Request(self, number).failed(None)
        finally:
            self.answered(number)

    async def _wait(self, request: int) -> None:
        try:
            why = await self._agent.wait_for_service()
        except Exception:
            logger.error("The wait for the model broke", exc_info=True)
            why = "gave_up"
        self.step(core.WaitOver(request, why))

    async def _end(self, want: Any) -> None:
        try:
            await self._agent.end_turn(want.how)
        finally:
            self.step(core.TurnWrappedUp(want.ticket))

    async def _follow(self, call: ModelCall) -> None:
        """See ``call`` to its end, and tell of it once the answer it stands in is whole."""
        goes_on = not await call.has_ended(self._patience)
        if call.request == self._request:
            await self._answered.wait()
        try:
            told = self._agent.call_ended(call, goes_on)
        except Exception:
            logger.error("The end of a call was not told", exc_info=True)
            told = None
        how = "ignored_stop" if goes_on else _how(call.ending)
        self._calls.pop(call.number, None)
        if not (call.background or call.call_id):
            self._ended[call.number] = call
        self.step(core.ToolResult(call.number, told, how))


def _how(ending: Ending | None) -> str:
    if ending is None:
        return "error"
    if ending.ok:
        return "ok"
    return "stopped" if ending.stopped else "error"


__all__ = ["Heard", "Loop", "LoopAgent", "Request", "Written"]
