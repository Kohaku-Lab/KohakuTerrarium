"""Creature wrapper for the Terrarium engine.

Every running agent is a :class:`Creature`; a standalone ``kt run`` is
a creature in a 1-creature graph, a recipe is several creatures in
one graph wired by channels.

Includes the wrapper plus a ``build_creature`` factory that handles
both ``AgentConfig`` (file path or object) and ``CreatureConfig``
(in-recipe shape) inputs.
"""

import asyncio
import os
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import contextmanager
from copy import copy
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.outputs.none import NoneOutput, leave_terminal
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.agent.notes.standing import notes_to_tell, standing_of
from kohakuterrarium.core.incoming.startup_output import startup_work_running
from kohakuterrarium.core.config.load import (
    AgentConfig,
    build_agent_config,
    load_agent_config,
)
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.core.config.types import SpawnConfig
from kohakuterrarium.core.conversation.context_snapshot import ContextSnapshot
from kohakuterrarium.core.environment import Environment
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.jobs.job import JobType, in_background
from kohakuterrarium.core.recovery.outage import go_on_event, service_back_event
from kohakuterrarium.core.token_ledger import (
    context_figures,
    token_snapshot,
)
from kohakuterrarium.core.tools.switch import usable_tools
from kohakuterrarium.core.turn import AgentEventStream, ReplyCapture, TurnResult
from kohakuterrarium.errors import AgentNotRunningError, EndedMeanwhileError
from kohakuterrarium.llm.profiles.access import creature_capabilities, selection_status
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.llm.profiles.resolve import _login_provider_for
from kohakuterrarium.packages.installed.at_fault import package_in
from kohakuterrarium.packages.walk import package_snapshot
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.modules.output.router.turn import TurnObserver, utc_now
from kohakuterrarium.session.history.inbound import CRASHED, RESTARTED
from kohakuterrarium.session.own.resuming import sifted_config
from kohakuterrarium.terrarium.attention.earlier import Joining
from kohakuterrarium.terrarium.attention.own_ways import OwnWays
from kohakuterrarium.terrarium.child_model import names_own_model
from kohakuterrarium.terrarium.config import CreatureConfig
from kohakuterrarium.terrarium.channels.channels import restore_listen_triggers
from kohakuterrarium.session.creature_ids import _safe_creature_id
from kohakuterrarium.terrarium.creature.naming import set_record_key
from kohakuterrarium.terrarium.creature.screens import screens_of
from kohakuterrarium.builtins.inputs.terminal import (
    TERMINAL_INPUT_TYPES,
    reads_terminal,
    replace_input,
)
from kohakuterrarium.terrarium.output_log import LogEntry, OutputLogCapture
from kohakuterrarium.terrarium.spawn.budget import spawn_facts
from kohakuterrarium.terrarium.spawn.duty import Duty
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.look import once
from kohakuterrarium.utils.logging import get_logger

in_all_languages = deferred("kohakuterrarium.core.config.words:in_all_languages")
bud_of = deferred("kohakuterrarium.terrarium.budding.descent:bud_of")

logger = get_logger(__name__)


def _id_in(store: Any) -> str:
    """The id of the session that ``store`` holds."""
    return str(store.meta["session_id"] or "") if "session_id" in store.meta else ""


# Engine bookkeeping that prevents Drive delivery until startup has settled;
# this state is not part of the agent's cognitive state.
RESTORATION_ADDED = "added"
RESTORATION_RESTORING = "restoring"
RESTORATION_STARTED = "started"
RESTORATION_STARTUP_SETTLED = "startup_settled"
RESTORATION_READY = "restoration_ready"


def _consume_task_exception(task: "asyncio.Task[Any]") -> None:
    if not task.cancelled():
        task.exception()


async def _inject_with_capture(agent: Any, message: Any, reply: ReplyCapture) -> None:
    try:
        await agent.inject_input(message, source="chat", capture=reply)
    except BaseException:
        reply.close()
        raise


# ---------------------------------------------------------------------------
# Creature — the engine's per-running-agent wrapper
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CutOff:
    """What tells a creature to go on; clients show ``shown`` when it says more."""

    text: str
    shown: str = ""
    # The restart, {id, at}, when it waits for the user to have it go on.
    restart: dict[str, Any] | None = None
    # Whether only the process of the creatures ended, and not all of KT.
    crashed: bool = False

    def event(self) -> TriggerEvent:
        trigger, detail = RESTARTED, "the server restarted"
        if self.crashed:
            trigger, detail = CRASHED, "the process of the creatures ended"
        return go_on_event(trigger, self.text, detail, shown=self.shown)


@dataclass
class Creature:
    """A running agent inside the Terrarium engine.

    A solo `kt run` creates one of these in a 1-creature graph; a
    terrarium recipe creates several in one graph wired by channels.
    Every per-creature endpoint (HTTP, WS, CLI, tools) reads from this
    one type.

    Programmatic usage::

        async with Terrarium() as t:
            alice = await t.add_creature("creatures/alice.yaml")
            async for chunk in alice.chat("hello"):
                print(chunk, end="", flush=True)
    """

    creature_id: str
    # What users and models see; ``record_key`` is what records are kept under.
    name: str
    agent: Agent
    graph_id: str = ""
    config: Any = None
    config_snapshot: dict[str, Any] | None = None
    source_ref: str | None = None
    config_name: str = ""
    config_ref: str | None = None
    build_pwd: str = ""
    injected_runtime: tuple[str, ...] = ()
    # What it still has to be given before it may work (``creature.settling``).
    unsettled: dict[str, Any] | None = None
    listen_channels: list[str] = field(default_factory=list)
    send_channels: list[str] = field(default_factory=list)
    output_log: OutputLogCapture | None = None
    # Elevate-only. True for creatures the user adds and for recipe members
    # marked ``root`` or ``privileged: true``; see ``spawn/budget.py``.
    is_privileged: bool = False
    # The creature that spawned this one, or took it over when its creator was
    # removed; None for creatures the user or a recipe added.
    parent_creature_id: str | None = None
    # What it owes that one, and what that one knows of it.
    duty: Duty = field(default_factory=Duty, repr=False)
    # How many creators were above it when it was made, a privileged one counting
    # as none, and its spawn limits; read both through ``spawn/budget.py``.
    generation: int = 1
    spawn: SpawnConfig = field(default_factory=SpawnConfig)
    # Creature_id of the privileged root created by the same recipe; None
    # for that root itself and for creatures not made by a rooted recipe.
    recipe_root_id: str | None = None
    # It listens to every channel to follow the team, as ``assign_root`` has it.
    follows_team: bool = False
    # What the recipe that added it and its team says in vain; one of them has it.
    recipe_notes: list[str] = field(default_factory=list)
    # Names shown before a rename, oldest first; they still resolve to this
    # creature while no other one is called by them.
    former_names: list[str] = field(default_factory=list)
    # The name before the first rename; empty until there is one.
    created_name: str = ""
    # Ids the creature had in earlier runs; they mean it only in its own graph.
    former_ids: tuple[str, ...] = ()
    # When it stopped listening to a channel, and what is known of one it will join.
    left_channels: dict[str, float] = field(default_factory=dict, repr=False)
    joining: dict[str, Joining] = field(default_factory=dict, repr=False)
    # How it reaches its group when that is not by the tools of a group.
    own_ways: OwnWays | None = field(default=None, repr=False)
    # Tools given to it as objects; no config or session holds them.
    given_tools: tuple[Any, ...] = ()
    # What it is a bud of (``terrarium.budding``); None for a creature that is none.
    descent: Any = None
    # Set while it writes what its original should know, after which it is removed.
    giving_back: bool = False
    # The id of its picture (see ``kohakuterrarium.looks``); empty until it is in a graph.
    look: str = ""
    # What its session keeps of the money of its team (``spawn/money.py``), once read.
    money_kept: dict[str, Any] = field(default_factory=dict, repr=False)
    money_store: Any = field(default=None, repr=False)
    # Its Drives that stopped and need the user, as the Drive runtime last told.
    stopped_drives: list[dict[str, Any]] = field(default_factory=list)
    # The session file that was created when this creature was added, if any.
    created_session: str | None = None
    # Set while a turn or jobs of it ended with its process and nobody has had it go on.
    cut_off: CutOff | None = None
    _going_on: "asyncio.Task[None] | None" = field(default=None, repr=False)

    # Internal queue for chat() output streaming.  Created lazily so
    # the dataclass stays trivially constructible.
    _output_queue: "asyncio.Queue[str | None] | None" = None
    _running: bool = False
    _stop_requested: bool = True
    _lifecycle_lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)
    # The start that is under way, and for each stop that is, whether it was requested.
    _starting: "asyncio.Future[None] | None" = field(default=None, repr=False)
    _stops: list[bool] = field(default_factory=list, repr=False)
    _chat_handler_installed: bool = False
    # Background task driving the agent's configured input module.
    # Spawned in ``start`` and reaped in ``stop`` — see ``start`` for
    # why this lives at the creature layer rather than inside Agent.
    _input_task: "asyncio.Task[None] | None" = None
    # Has ``start()`` ever been called? Used to distinguish "not yet
    # started" from "stopped" in :attr:`status`. ``_running`` alone
    # cannot tell them apart because both states leave it ``False``.
    _ever_started: bool = False
    _started_at: str | None = field(default=None, init=False, repr=False, compare=False)
    # If the input-driver task exits with an exception, the exception
    # is captured here so :attr:`status` can report ``"error"`` until
    # the next ``start()`` clears it.
    _input_loop_error: BaseException | None = None
    # Force-stop marker distinguishes a creature that was killed from one
    # plainly stopped. Cleared on the next start().
    _killed: bool = False
    # The restoration barrier is runtime-only readiness state that the engine's
    # Drive runtime gates reconciliation on. Transitions:
    # added -> restoring -> started -> startup_settled -> restoration_ready.
    _restoration_state: str = RESTORATION_ADDED
    _restoration_ready_event: "asyncio.Event | None" = None
    _restoration_task: "asyncio.Task[None] | None" = None
    _input_loop_error_at: str | None = field(
        default=None, init=False, repr=False, compare=False
    )
    _turn_observer: TurnObserver | None = field(
        default=None, init=False, repr=False, compare=False
    )
    # Called when a turn begins, waits for the user, goes on or ends.
    on_turn: Callable[["Creature", bool], None] | None = field(
        default=None, init=False, repr=False, compare=False
    )
    # The number of the turn, whether it ran, whether it asked and which service
    # it waited for, as last told, with its open questions.
    _turn_told: tuple[int, bool, bool, dict[str, Any] | None, list[str]] = field(
        default=(0, False, False, None, []), init=False, repr=False, compare=False
    )

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------

    def turn_status(self) -> dict[str, Any] | None:
        if self._turn_observer is None:
            return None
        try:
            turn = self._turn_observer.read(
                self.agent, input_failed_at=self._input_loop_error_at
            )
        except Exception:
            return None
        if self.cut_off is not None:
            if self._turn_observer.started_at is None and turn["state"] == "idle":
                by = {"restart": self.cut_off.restart} if self.cut_off.restart else {}
                return {**turn, "state": "interrupted", "cut_off": True, **by}
            # Another turn has started since.
            self.cut_off = None
        if turn["state"] == "failed" and self._turn_observer.service_failed:
            return {**turn, "cut_off": True}
        return turn

    @property
    def turn_problem(self) -> str:
        """Why the last turn failed or was stopped; empty when it was not."""
        if self._input_loop_error is not None:
            return str(self._input_loop_error)
        return self._turn_observer.why if self._turn_observer is not None else ""

    @property
    def config_notes(self) -> list[str]:
        """What its config, and the recipe it leads, say and KT cannot use."""
        return [*notes_to_tell(self.agent), *self.recipe_notes]

    def _turn_changed(self) -> None:
        """Tell ``on_turn`` when the turn or what it asks is other than it was told."""
        in_turn = self._turn_observer.in_turn
        widgets = self.agent.output_router.widgets
        if in_turn:
            widgets.questions.goes_on()
        asks = widgets.open_asks()
        outage = self.agent.outage.told()
        open_ones = [question["id"] for question in widgets.questions.listed]
        waits = self.cut_off is not None
        now = (self._turn_observer.number, in_turn, asks, outage, open_ones, waits)
        if now == self._turn_told:
            return
        self._turn_told = now
        if self.on_turn is not None:
            self.on_turn(self, in_turn)

    def recall_turn(self, record: dict[str, Any], stands: bool) -> None:
        """Know the last turn of an earlier boot by its run ``record``: that it failed, or
        ``stands`` still for an answer of the user.
        """
        began, ended = record.get("started_at"), record.get("ended_at")
        failed = bool(record.get("failed") and ended)
        if not (began and (failed or stands)) or self._turn_observer is None:
            return
        if stands:
            self.agent.output_router.widgets.questions.stood_still_since(began)
        if failed:
            service_failed = bool(record.get("service_failed"))
            self._turn_observer.recall_failure(began, ended, service_failed)
        if self.on_turn is not None:
            self.on_turn(self, False)

    def recall_first_task(self, record: dict[str, Any]) -> None:
        """Know from its run ``record`` whether it still owes its creator an answer."""
        self.duty.recall(record)

    @property
    def goes_on(self) -> bool:
        """Whether it was told to go on with what a restart cut off."""
        return self._going_on is not None

    @property
    def begins_to_go_on(self) -> bool:
        """Whether it was told so and the word is not on its queue yet."""
        return self._going_on is not None and not self._going_on.done()

    def stand_cut_off(self, cut_off: CutOff) -> None:
        """Wait with a turn that was cut off until something has it go on."""
        self.cut_off = cut_off
        if self._turn_observer is not None:
            self._turn_changed()

    def stand_unless(
        self,
        cut_off: CutOff,
        unless: Callable[[], Awaitable[bool]],
        then: Callable[[], None],
    ) -> None:
        """Like :meth:`stand_cut_off` once ``unless`` came out false, followed by ``then``.

        When it comes true its work comes back to it in another way.
        """
        self.cut_off = None
        self._going_on = asyncio.create_task(self._stand_if_left(cut_off, unless, then))

    async def _stand_if_left(
        self,
        cut_off: CutOff,
        unless: Callable[[], Awaitable[bool]],
        then: Callable[[], None],
    ) -> None:
        try:
            await self.wait_restoration_ready()
            if await unless():
                return
        except Exception as exc:
            logger.warning(
                "It is not known whether the work of a creature comes back",
                creature=self.name,
                error=str(exc),
            )
        self._going_on = None
        observer = self._turn_observer
        if observer is None or observer.started_at is None:
            self.stand_cut_off(cut_off)
            then()

    def go_on(self, unless: Callable[[], Awaitable[bool]] | None = None) -> bool:
        """Have it go on with what was cut off; whether there was something.

        When ``unless`` comes true its work comes back to it in another way.
        """
        cut_off, self.cut_off = self.cut_off, None
        observer = self._turn_observer
        if cut_off is not None:
            told = self._tell_to_go_on(cut_off.event(), unless)
        elif observer is not None and observer.service_failed:
            observer.service_failed = False
            told = self._tell_to_go_on(service_back_event())
        else:
            return False
        self._going_on = asyncio.create_task(told)
        if cut_off is not None and observer is not None:
            self._turn_changed()
        return True

    async def _tell_to_go_on(
        self,
        event: TriggerEvent,
        unless: Callable[[], Awaitable[bool]] | None = None,
    ) -> None:
        try:
            await self.wait_restoration_ready()
            if unless is not None and await unless():
                return
            if not self.agent.is_running:
                raise AgentNotRunningError(f"{self.name!r} is not running")
            self.agent.post_event(event)
        except Exception as exc:
            logger.warning(
                "a creature was not told to go on", creature=self.name, error=str(exc)
            )

    def capture_context(self) -> ContextSnapshot:
        """Capture the underlying agent's immutable context snapshot."""
        return self.agent.capture_context()

    async def start(self, *, requested: bool = True) -> None:
        """Start the underlying agent.  Idempotent.

        Also spawns ``Agent._drive_input`` as a background task so the
        configured input module's polling loop is driven by the engine
        path (the standalone ``Agent.run`` path drives it directly).
        Without this, headless agents (Discord bot, webhook listener,
        custom polling input) never consume their queues — their
        ``get_input`` is the only place ``_process_event`` is reached
        for non-trigger, non-channel input. Cheap for ``NoneInput``-
        backed creatures: ``get_input`` blocks on the stop event.

        The ``_drive_input`` lookup is tolerant — agent-likes used in
        tests or specialized hosts that don't expose this hook simply
        skip the spawn (they're presumed to drive their own loop).
        """
        async with self._lifecycle_lock:
            if self._stops:
                self._gave_way()
                return
            # It may have reached a limit of its own a moment ago.
            ended = getattr(self.agent, "ended_itself", False)
            if self._running and not ended:
                return
            if requested:
                self._stop_requested = False
            elif self._stop_requested:
                return
            self._ensure_chat_pipe()
            self._restoration_state = RESTORATION_RESTORING
            gave_way = False
            try:
                restore_listen_triggers(self)
                if self._turn_observer is None:
                    router = getattr(self.agent, "output_router", None)
                    if isinstance(router, OutputRouter):
                        self._turn_observer = TurnObserver(self._turn_changed)
                        router.add_secondary(self._turn_observer)
                gave_way = not await self._start_to_end(ended)
                if gave_way:
                    raise EndedMeanwhileError("stopped", f"Creature {self.name!r}")
            except BaseException:
                self._restoration_state = RESTORATION_ADDED
                try:
                    await self.agent.stop()
                except Exception as cleanup_error:
                    logger.error(
                        "Creature startup rollback failed",
                        creature_id=self.creature_id,
                        creature_name=self.name,
                        error=str(cleanup_error),
                        exc_info=True,
                    )
                if gave_way:
                    self._gave_way()
                    return
                raise
            self._running = True
            self._ever_started = True
            self._started_at = utc_now()
            self._input_loop_error = None
            self._input_loop_error_at = None
            self._killed = False
            self._restoration_state = RESTORATION_STARTED
            drive_input = getattr(self.agent, "_drive_input", None)
            if callable(drive_input):
                self._input_task = asyncio.create_task(
                    drive_input(),
                    name=f"creature-input-{self.creature_id}",
                )
                self._input_task.add_done_callback(self._on_input_task_done)
            self._arm_restoration_barrier()
            logger.info(
                "Creature started",
                creature_id=self.creature_id,
                creature_name=self.name,
            )

    async def _start_to_end(self, ended: bool) -> bool:
        """Start the agent; False when a stop ended that."""
        start = self._starting = asyncio.ensure_future(self._start_agent(ended))
        try:
            await asyncio.wait({start})
        except asyncio.CancelledError:
            start.cancel()
            await asyncio.wait({start})
            raise
        finally:
            self._starting = None
        if start.cancelled() and self._stops:
            return False
        start.result()
        return True

    @contextmanager
    def kept_stopped(self) -> Iterator[None]:
        """Until this is over, every start gives way as to a stop that was requested."""
        self._stops.append(True)
        try:
            yield
        finally:
            self._stops.remove(True)

    async def _start_agent(self, ended: bool) -> None:
        if ended:
            await self.agent.stop()
            await self._reap_input_task()
        await self.agent.start()

    def _gave_way(self) -> None:
        """A start ends for a stop: well when the creature stays, stopped."""
        if not all(self._stops):
            raise EndedMeanwhileError("stopped", f"Creature {self.name!r}")

    @property
    def is_starting(self) -> bool:
        """Whether a start is under way, which a stop ends."""
        return self._starting is not None

    def _ensure_restoration_event(self) -> "asyncio.Event":
        if self._restoration_ready_event is None:
            self._restoration_ready_event = asyncio.Event()
        return self._restoration_ready_event

    def _arm_restoration_barrier(self) -> None:
        """Spawn the task that waits for the agent's startup trigger to
        settle, then flips the creature to ``restoration_ready``."""
        self._ensure_restoration_event().clear()
        self._restoration_task = asyncio.create_task(
            self._run_restoration_barrier(),
            name=f"creature-barrier-{self.creature_id}",
        )

    async def _run_restoration_barrier(self) -> None:
        """Await startup-trigger settlement, then mark restoration-ready.

        An agent-like without the ``_startup_settled`` observable (test
        fakes) is treated as settled immediately — there is no startup
        turn to wait for."""
        settled = getattr(self.agent, "_startup_settled", None)
        if settled is not None and hasattr(settled, "wait"):
            try:
                await settled.wait()
            except asyncio.CancelledError:
                return
        self._restoration_state = RESTORATION_STARTUP_SETTLED
        self._restoration_state = RESTORATION_READY
        self._ensure_restoration_event().set()

    @property
    def restoration_state(self) -> str:
        """Current restoration-barrier state."""
        return self._restoration_state

    @property
    def restoration_ready(self) -> bool:
        """Whether the restoration barrier has been crossed — Drive
        reconciliation for this creature is gated on it."""
        return self._restoration_state == RESTORATION_READY

    async def wait_restoration_ready(self) -> None:
        """Await restoration unless lifecycle stop intent supersedes it."""
        if self.restoration_ready or self._stop_requested:
            return
        await self._ensure_restoration_event().wait()

    def _on_input_task_done(self, task: "asyncio.Task[None]") -> None:
        """Mark the creature host stopped once its input loop exits.

        The loop ends naturally when the input module signals
        ``exit_requested``, when ``Agent.stop`` flips ``_running``, or
        when an unexpected exception escapes. Flipping ``_running``
        here lets external lifecycle drivers (``kt run`` sleep loop,
        engine ``__aexit__``) notice and proceed to ``stop``.
        """
        if self._input_task not in (task, None):
            return
        if task.cancelled():
            self._running = False
            return
        exc = task.exception()
        if exc is not None and not isinstance(exc, asyncio.CancelledError):
            logger.error(
                "Creature input loop exited with error",
                creature_id=self.creature_id,
                creature_name=self.name,
                error=str(exc),
            )
            self._input_loop_error = exc
            self._input_loop_error_at = utc_now()
        self._running = False

    async def stop(self, *, requested: bool = True) -> None:
        """Stop the underlying agent and close the chat pipe; a start ends for it.

        Who started it gets :class:`EndedMeanwhileError` unless this is ``requested``.
        """
        if requested:
            self._stop_requested = True
        self._stops.append(requested)
        if self._starting is not None:
            self._starting.cancel()
        try:
            await self._stop()
        finally:
            self._stops.remove(requested)

    async def _stop(self) -> None:
        async with self._lifecycle_lock:
            if not self._running and self._input_task is None:
                return
            self._running = False
            self._restoration_state = RESTORATION_ADDED
            self._teardown_restoration_barrier()
            if self._output_queue is not None:
                self._output_queue.put_nowait(None)
            # Stopping the agent flips ``Agent._running`` and stops the
            # input module, which unblocks ``get_input`` and lets the
            # background loop exit on its own.
            await self.agent.stop()
            await self._reap_input_task()
            logger.info(
                "Creature stopped",
                creature_id=self.creature_id,
                creature_name=self.name,
            )

    def _teardown_restoration_barrier(self) -> None:
        """Cancel restoration and release waiters superseded by stop."""
        task = self._restoration_task
        self._restoration_task = None
        if task is not None and not task.done():
            task.cancel()
        if self._restoration_ready_event is not None:
            self._restoration_ready_event.set()

    async def _reap_input_task(self) -> None:
        """Wait for the input-driver task to exit, cancelling on timeout."""
        task = self._input_task
        if task is None:
            return
        self._input_task = None
        if task.done():
            return
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=5.0)
        except asyncio.TimeoutError:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception as e:
                logger.warning(
                    "input task cancel ended with exception",
                    creature_id=self.creature_id,
                    error=str(e),
                    exc_info=True,
                )
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.warning(
                "input task raised on stop",
                creature_id=self.creature_id,
                error=str(e),
                exc_info=True,
            )

    @property
    def is_running(self) -> bool:
        """Convenience shortcut over the ground-truth :attr:`status`: the
        creature is alive and message-eligible (``status`` is ``"idle"`` or
        ``"busy"``).  ``status`` is authoritative; this is derived from it."""
        return self.status in ("idle", "busy")

    @property
    def running_since(self) -> str | None:
        """When it was last started; ``None`` while it does not run."""
        return self._started_at if self.is_running else None

    @property
    def idle_since(self) -> str | None:
        """When its last turn ended; ``None`` while it works or before its first one."""
        observer = self._turn_observer
        return observer.ended_at if observer and self.status == "idle" else None

    @property
    def input_finished(self) -> bool:
        """Whether the configured input asked to exit and its last turn is over."""
        task = self._input_task
        if task is None or not task.done():
            return False
        return bool(getattr(self.agent.input, "exit_requested", False))

    @property
    def stop_requested(self) -> bool:
        return self._stop_requested

    def is_naturally_idle(self) -> bool:
        if self._stop_requested or self.agent.is_running:
            return False
        if self._turn_work_pending():
            return False
        return not self._background_work_pending()

    def _turn_work_pending(self) -> bool:
        """Whether a turn runs, its end included, or an input waits for one."""
        return self.agent.is_processing

    def _background_work_pending(self) -> bool:
        if self.agent.model_calls:
            return True
        executor = getattr(self.agent, "executor", None)
        if executor is not None and executor.get_running_jobs():
            return True
        manager = getattr(self.agent, "subagent_manager", None)
        return manager is not None and bool(manager.get_running_jobs())

    @property
    def status(self) -> str:
        """Lifecycle status — what the creature is doing right now.

        Replacement for the legacy ``running: bool`` view used by
        ``group_status``. ``running`` collapsed several distinct states
        (never-started, mid-turn, idle-waiting, stopped, crashed) into a
        single boolean that flipped to ``False`` whenever the input
        loop exited, even on clean stop — so a privileged caller could
        not tell whether a worker was idle, busy, or dead.

        Values:

        - ``"not_started"``: ``start()`` has never completed.
        - ``"error"``: the input loop exited with an exception that
          was not a normal cancel. Cleared on the next ``start()``.
        - ``"busy"``: a turn is in flight, until it begins to tell of its end.
        - ``"idle"``: the agent is alive and waiting for input / a
          trigger / a channel message.
        - ``"stopped"``: the agent is no longer running (``stop()`` was
          called, or a standalone ``run_forever`` loop finished); it is no
          longer servicing events. NOTE: an engine worker whose ``_drive_input``
          task idles out keeps a live agent (``agent.is_running`` stays True),
          so it stays ``"idle"`` — still able to receive channel / group_send
          messages — not ``"stopped"``.
        """
        if not self._ever_started:
            return "not_started"
        if self._input_loop_error is not None:
            return "error"
        if not self.agent.is_running:
            return "stopped"
        return "busy" if self._is_busy() else "idle"

    def _is_busy(self) -> bool:
        """Whether a turn runs that has more to do than to tell of its end."""
        turn = self.agent.running_turn
        return self.agent.in_turn and (turn is None or not turn.how)

    @property
    def paused(self) -> bool:
        """Whether the creature is warm-paused. Orthogonal to
        :attr:`status`/:attr:`is_running` — a paused creature stays alive
        and warm, it just admits no new turns until resumed."""
        return bool(getattr(self.agent, "_paused", False))

    @property
    def killed(self) -> bool:
        """Whether this creature was force-stopped via a kill operation.
        Cleared on the next :meth:`start`."""
        return self._killed

    def pause(self) -> None:
        """Warm-pause the underlying agent (thin delegate — see
        :meth:`Agent.pause`)."""
        self.agent.pause()

    def resume(self) -> None:
        """Resume the underlying agent from a warm pause (thin delegate —
        see :meth:`Agent.resume`)."""
        self.agent.resume()

    # ------------------------------------------------------------------
    # typed turn drivers — the programmatic chat surface
    # ------------------------------------------------------------------

    async def run(self, content, **kwargs):
        """Drive one full turn; return a
        :class:`~kohakuterrarium.core.turn.TurnResult`.

        Delegates to :meth:`Agent.run` — see it for ``timeout=`` /
        ``raise_on_error=`` semantics (a failed turn RAISES by default,
        a timed-out one is actually interrupted).
        """
        return await self.agent.run(content, **kwargs)

    def run_stream(self, content, **kwargs):
        """Drive one turn, yielding typed
        :class:`~kohakuterrarium.core.turn.TurnEvent`\\ s live
        (``TextChunk`` / ``Activity`` / final ``TurnEnded``).
        """
        return self.agent.run_stream(content, **kwargs)

    def attach(self) -> AgentEventStream:
        """Observe this creature's output as typed events.

        Non-destructive and multi-consumer: every ``attach()`` gets its
        own stream; the default output, session store, and concurrent
        turns are unaffected.  Captures out-of-band turns (triggers,
        channel messages) too — everything the output router fans out.

        Usage::

            async with creature.attach() as stream:
                async for ev in stream:
                    ...
        """
        return AgentEventStream(self.agent)

    # ------------------------------------------------------------------
    # chat — streaming inject_input + output drain (text-only sugar)
    # ------------------------------------------------------------------

    async def inject_input(
        self,
        message: str | list[dict],
        *,
        source: str = "chat",
    ) -> None:
        """Push input into the agent without consuming output."""
        await self.agent.inject_input(message, source=source)

    async def inject_event(
        self,
        event: TriggerEvent,
        *,
        correlation_id: str | None = None,
        timeout: float | None = None,
        raise_on_error: bool = False,
    ) -> TurnResult:
        """Drive a pre-built :class:`TriggerEvent` and return its correlated
        :class:`TurnResult` through the public creature ingress.

        This is the seam the Terrarium Drive dispatcher delivers over. It
        distinguishes *rejected-because-stopped* (``status="rejected"``,
        never silent) from an admitted turn that settled
        ``ok``/``error``/``timeout``/``interrupted``; ``correlation_id``
        (the delivery id) rides ``event.context`` to turn finalization and
        back onto the result.  No private ``Agent._process_event`` call.
        """
        if correlation_id is not None:
            if event.context is None:
                event.context = {}
            event.context.setdefault("correlation_id", correlation_id)
        return await self.agent.run_event(
            event, timeout=timeout, raise_on_error=raise_on_error
        )

    def withdraw_event(self, correlation_id: str) -> bool:
        """Take an event of :meth:`inject_event` back; ``False`` once its turn began."""
        return self.agent.withdraw_queued(correlation_id)

    async def chat(self, message: str | list[dict]) -> AsyncIterator[str]:
        """Inject ``message`` and stream the agent's text response.

        Yields chunks until the reply is complete: the turn the message opens
        or joins through its end, including later rounds that answer it, and
        any command continuation the input runs. Background work the turn
        dispatches reports in later turns that do not belong to this chat.
        Used by HTTP / WS chat endpoints and by tests.
        """
        self._ensure_chat_pipe()
        if isinstance(self.agent, Agent):
            reply = ReplyCapture()
            inject_task = asyncio.create_task(
                _inject_with_capture(self.agent, message, reply)
            )
            inject_task.add_done_callback(_consume_task_exception)
            while (chunk := await reply.chunks.get()) is not None:
                yield chunk
            await inject_task
            return
        q = self._output_queue
        assert q is not None
        while not q.empty():
            try:
                q.get_nowait()
            except asyncio.QueueEmpty:
                break
        inject_task = asyncio.create_task(
            self.agent.inject_input(message, source="chat")
        )
        inject_task.add_done_callback(_consume_task_exception)
        while not inject_task.done():
            getter = asyncio.create_task(q.get())
            done, _ = await asyncio.wait(
                {getter, inject_task}, return_when=asyncio.FIRST_COMPLETED
            )
            if getter in done:
                chunk = getter.result()
                if chunk is None:
                    break
                yield chunk
                continue
            getter.cancel()
            await asyncio.gather(getter, return_exceptions=True)
        while not q.empty():
            try:
                chunk = q.get_nowait()
            except asyncio.QueueEmpty:
                break
            if chunk is None:
                break
            yield chunk
        await inject_task

    def _ensure_chat_pipe(self) -> None:
        """Lazily wire a non-Agent stand-in's output handler to our queue."""
        if self._output_queue is None:
            self._output_queue = asyncio.Queue()
        if not self._chat_handler_installed and not isinstance(self.agent, Agent):
            self.agent.set_output_handler(self._on_output_chunk)
            self._chat_handler_installed = True

    def _on_output_chunk(self, text: str) -> None:
        if self._output_queue is None or startup_work_running(self.agent):
            return
        self._output_queue.put_nowait(text)

    # ------------------------------------------------------------------
    # status — preserves the dict shape today's frontend reads
    # ------------------------------------------------------------------

    def get_status(self) -> dict:
        """Return a status dict for HTTP / WS / TUI consumers.

        Every field the frontend reads is included — model,
        max_context, compact_threshold, running ``token_usage`` and
        ``context_tokens``, provider, session_id, tools, subagents, pwd,
        plus ``is_privileged`` / ``parent_creature_id`` for the
        group-tools view.
        """
        agent = self.agent
        model = (
            getattr(agent.llm, "model", "")
            or getattr(getattr(agent.llm, "config", None), "model", "")
            or agent.config.model
        )
        llm_identifier = ""
        get_ident = getattr(agent, "llm_identifier", None)
        if callable(get_ident):
            try:
                llm_identifier = get_ident() or ""
            except Exception as e:
                logger.warning(
                    "llm_identifier resolve failed", error=str(e), exc_info=True
                )
        tokens = token_snapshot(agent)

        profile_data: dict[str, str] = {"provider": getattr(agent.llm, "provider", "")}
        api_key_env = getattr(agent.llm, "api_key_env", "")
        if api_key_env:
            profile_data["api_key_env"] = api_key_env
        base_url = getattr(agent.llm, "base_url", "")
        if base_url:
            profile_data["base_url"] = base_url
        provider = _login_provider_for(profile_data)

        session_id = ""
        if store := agent.session_store:
            try:
                session_id = once(("session_id", id(store)), partial(_id_in, store))
            except Exception as e:
                logger.warning(
                    "Failed to load session meta",
                    error=str(e),
                    exc_info=True,
                )

        pwd = ""
        if hasattr(agent, "executor") and agent.executor:
            pwd = str(agent.executor._working_dir)

        return {
            "agent_id": self.creature_id,
            "creature_id": self.creature_id,
            "former_ids": list(self.former_ids),
            "turn": self.turn_status(),
            "graph_id": self.graph_id,
            "name": self.name,
            "config_name": self.config_name,
            "config_ref": self.config_ref,
            "look": self.look,
            "model": model,
            "llm_name": llm_identifier,
            "provider": provider,
            "session_id": session_id,
            **context_figures(agent),
            "token_usage": tokens["token_usage"],
            "context_tokens": tokens["context_tokens"],
            "running": self.is_running,
            "running_since": self.running_since,
            "paused": self.paused,
            "killed": self._killed,
            "is_processing": self._is_busy(),
            "helpers": _helpers_of(agent),
            "screens": screens_of(agent),
            "tools": agent.tools,
            "usable_tools": usable_tools(agent),
            "disabled_tools": sorted(getattr(agent, "disabled_tools", ())),
            "subagents": agent.subagents,
            "pwd": pwd,
            "works_at": agent.place_facts() if hasattr(agent, "place_facts") else None,
            "listen_channels": list(self.listen_channels),
            "send_channels": list(self.send_channels),
            "is_privileged": self.is_privileged,
            "parent_creature_id": self.parent_creature_id,
            "bud_of": bud_of(self),
            "spawn": spawn_facts(self),
            "recipe_root_id": self.recipe_root_id,
            # what its config says and KT cannot use, in the languages of the page
            "config_notes": [
                {
                    "text": note,
                    "said": in_all_languages(note),
                    "package": package_in(note),
                }
                for note in notes_to_tell(agent)
            ]
            + [
                {"text": note, "said": in_all_languages(note), "of_recipe": True}
                for note in self.recipe_notes
            ],
            "standing": standing_of(agent),
            "capabilities": creature_capabilities(agent),
            **({"guest": agent.presence()} if is_guest(agent) else {}),
            **selection_status(agent),
        }

    # ------------------------------------------------------------------
    # output log helpers
    # ------------------------------------------------------------------

    def keep_output_log(self, size: int) -> None:
        """Keep the newest ``size`` texts and activities from now on."""
        router = self.agent.output_router
        if self.output_log is not None:
            router.remove_secondary(self.output_log)
        self.output_log = OutputLogCapture(size)
        router.add_secondary(self.output_log)

    def get_log_entries(self, last_n: int = 20) -> list[LogEntry]:
        """The newest entries of the output log; none without ``output_log``."""
        if self.output_log:
            return self.output_log.get_entries(last_n=last_n)
        return []

    def get_log_text(self, last_n: int = 10) -> str:
        """The newest texts of the output log, without activities."""
        if self.output_log:
            return self.output_log.get_text(last_n=last_n)
        return ""


# ---------------------------------------------------------------------------
# build_creature — accepts the three input shapes the engine sees
# ---------------------------------------------------------------------------


CreatureBuildInput = AgentConfig | CreatureConfig | str | Path


def _helpers_of(agent: Agent) -> dict[str, int] | None:
    """How many sub-agents and background commands work for an agent now; None if it cannot be told."""
    try:
        commands = [
            job
            for job in agent.executor.get_running_jobs()
            if job.job_type is not JobType.SUBAGENT and in_background(agent, job.job_id)
        ]
        subagents = agent.subagent_manager.get_running_jobs()
    except AttributeError:
        return None
    return {"subagents": len(subagents), "commands": len(commands)}


def _with_terrarium_plugin_defaults(config: AgentConfig) -> AgentConfig:
    """Enable Terrarium-wide plugin defaults without importing implementations."""
    defaults = list(config.default_plugins)
    if "goal" not in defaults:
        defaults.append("goal")
    config.default_plugins = defaults
    return config


def _runtime_injection_labels(llm, tools, plugins) -> tuple[str, ...]:
    return tuple(
        label
        for label, value in (
            ("llm_provider", llm if not isinstance(llm, (str, type(None))) else None),
            ("tools", tools),
            ("plugins", plugins),
        )
        if value
    )


def _build_provenance(
    agent: Agent,
    *,
    source_ref: str | None,
    injected_runtime: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Capture the resolved declarative inputs needed to rebuild a creature."""
    try:
        config_snapshot = pack_agent_config(agent.config)
    except TypeError:
        config_snapshot = None
    return {
        "config_snapshot": config_snapshot,
        "source_ref": source_ref,
        "config_name": str(getattr(agent.config, "name", "") or ""),
        "config_ref": source_ref,
        "build_pwd": str(
            getattr(getattr(agent, "executor", None), "_working_dir", None)
            or os.getcwd()
        ),
        "injected_runtime": injected_runtime,
    }


def apply_creature_name(creature: "Creature", name: str) -> None:
    """Name a creature that has no history yet: its record key and what is shown.

    ``engine.add_creature`` applies a spawn-time ``name`` with it. A creature
    that already runs is renamed by ``creature.naming.rename_creature``, which
    leaves the record key alone.
    """
    creature.name = name
    set_record_key(creature, name)
    executor = getattr(getattr(creature, "agent", None), "executor", None)
    if executor is not None and hasattr(executor, "_agent_name"):
        executor._agent_name = name


def check_io(io: str) -> None:
    """Refuse a value that :func:`build_creature` does not know."""
    if io not in ("config", "none", "hosted", "headless"):
        raise ValueError(
            f"io= must be 'config', 'none', 'hosted' or 'headless' — got {io!r}"
        )


def config_ahead(config: CreatureBuildInput) -> AgentConfig:
    """The config that :func:`build_creature` is going to use for ``config``; it takes it
    from here in the same look (blocking)."""
    if isinstance(config, CreatureConfig):
        return build_agent_config.ahead(
            config.config_data, config.base_dir, place=config.place
        )
    return (
        config if isinstance(config, AgentConfig) else load_agent_config.ahead(config)
    )


def build_creature(
    config: CreatureBuildInput,
    *,
    creature_id: str | None = None,
    graph_id: str = "",
    pwd: str | None = None,
    llm: Any = None,
    environment: Environment | None = None,
    io: str | None = None,
    strict: bool = True,
    tools: list[Any] | None = None,
    plugins: list[Any] | None = None,
    fallback_llm: str | None = None,
    works_at: str | None = None,
    package_tools_here: bool | None = None,
) -> Creature:
    """Build a :class:`Creature` from any of the supported config shapes.

    Covers the no-channel path (solo creature, terrarium environment
    defaulted).  Channel injection happens later when the creature is
    connected via the engine's ``connect`` API.

    Accepted ``config`` types:

    - ``str`` / ``Path`` — path to a creature config file (or a
      ``@pkg/...`` reference).  Loaded via ``Agent.from_path``.
    - ``AgentConfig`` — already-loaded standalone config.  Wrapped via
      ``Agent(config, ...)``.
    - ``CreatureConfig`` — in-recipe creature dict.  Loaded via
      ``build_agent_config(config_data, base_dir)`` then ``Agent(...)``.

    ``io`` selects how much of the config's I/O boots; the default is
    ``"none"`` for a ``CreatureConfig`` and ``"config"`` for the others:

    - ``"config"`` — the config's input + output run as declared (the
      standalone ``kt run`` path).  A ``CreatureConfig`` whose input
      reads the terminal gets :class:`NoneInput` instead.
    - ``"none"`` — input forced to :class:`NoneInput`; config output
      still boots.  A creature managed by the Studio / Lab layer is
      driven entirely through the attach WebSocket — it must NEVER
      boot its config's own ``input: cli`` loop, which on a worker
      process would hijack the terminal's stdin.
    - ``"hosted"`` — as ``"none"``, and an output that prints on the
      terminal is left out: a server's log is no place for what is said.
    - ``"headless"`` — input forced to :class:`NoneInput` AND the
      default output forced to :class:`NoneOutput`.  For batch /
      programmatic runs: agent text is consumed via ``run_stream`` /
      the session store, and N concurrent agents must not interleave
      writes on the console.  Named outputs from the config are
      preserved.

    ``fallback_llm`` selects the model when neither ``llm`` nor the config does.
    ``works_at`` and ``package_tools_here`` go before those of the config; an empty
    ``works_at`` is this computer.
    """
    if io is None:
        io = "none" if isinstance(config, CreatureConfig) else "config"
    check_io(io)
    with package_snapshot():
        return _build_creature_from_config(
            config,
            creature_id=creature_id,
            graph_id=graph_id,
            pwd=pwd,
            llm=llm,
            environment=environment,
            io=io,
            strict=strict,
            tools=tools,
            plugins=plugins,
            fallback_llm=fallback_llm,
            placed={"works_at": works_at, "package_tools_here": package_tools_here},
        )


def _build_creature_from_config(
    config: CreatureBuildInput,
    *,
    creature_id: str | None,
    graph_id: str,
    pwd: str | None,
    llm: Any,
    environment: Environment | None,
    io: str,
    strict: bool,
    tools: list[Any] | None,
    plugins: list[Any] | None,
    fallback_llm: str | None = None,
    placed: dict[str, Any] | None = None,
) -> Creature:
    """Load the config, whatever its shape, and build the one agent for it."""
    member = copy(config) if isinstance(config, CreatureConfig) else None
    source_ref = None
    if member is not None:
        agent_config = build_agent_config(
            member.config_data, member.base_dir, place=member.place
        )
        # A recipe member keeps its session under its own name.
        session_key = member.name
        source_ref = str(member.config_data.get("base_config") or "") or None
    elif isinstance(config, AgentConfig):
        agent_config = copy(config)
        session_key = creature_id or config.name
    elif isinstance(config, (str, Path)):
        agent_config = load_agent_config(config)
        session_key = creature_id or Path(config).stem
        source_ref = str(config)
    else:
        raise TypeError(
            f"build_creature: unsupported config type {type(config).__name__!r}"
        )
    agent_config, left_out = sifted_config(agent_config)
    agent_config = _with_terrarium_plugin_defaults(agent_config)
    placed = {key: one for key, one in (placed or {}).items() if one is not None}
    if placed:
        agent_config = replace(agent_config, **placed)
    if llm is None and fallback_llm and not names_own_model(agent_config):
        # Not picked for it: what its config writes about the model still counts, but
        # not what is there only in case nobody chose a model.
        unset = dict.fromkeys(agent_config.fallback_settings)
        agent_config = replace(
            agent_config, llm_profile=fallback_llm, model="", fallback_settings=[]
        )
        agent_config = replace(agent_config, **unset)
    # One terminal cannot serve a whole team.
    no_input = io != "config" or (
        member is not None and agent_config.input.type in TERMINAL_INPUT_TYPES
    )
    session = (
        environment.fresh_session(session_key) if environment is not None else None
    )
    agent = Agent(
        agent_config,
        input_module=NoneInput() if no_input else None,
        output_module=NoneOutput() if io == "headless" else None,
        session=session,
        environment=environment,
        llm=llm,
        pwd=pwd,
        strict=strict,
        tools=tools,
        plugins=plugins,
    )
    agent.left_out = left_out or agent.left_out
    if io == "hosted":
        leave_terminal(agent.output_router)
    # An input that fails to load falls back to the terminal.
    if member is not None and reads_terminal(agent.input):
        replace_input(agent)
    shown = member or agent_config
    creature = Creature(
        creature_id=creature_id or _safe_creature_id(shown.name),
        name=shown.name,
        agent=agent,
        graph_id=graph_id,
        config=shown,
        listen_channels=list(member.listen_channels) if member else [],
        send_channels=list(member.send_channels) if member else [],
        given_tools=tuple(tools or ()),
        **_build_provenance(
            agent,
            source_ref=source_ref,
            injected_runtime=_runtime_injection_labels(llm, tools, plugins),
        ),
    )
    if member is not None and member.output_log:
        creature.keep_output_log(member.output_log_size)
    return creature


# ``_safe_creature_id`` / ``_clean_creature_name`` / ``_decode_creature_name``
# live in the leaf :mod:`terrarium.creature_ids` (shared with the Drive resume
# remap without cross-importing the heavy Agent graph); re-exported here for
# existing callers (``resume.py`` imports ``_safe_creature_id`` from here).
