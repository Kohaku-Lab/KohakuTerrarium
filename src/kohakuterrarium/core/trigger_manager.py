"""Lifecycle, scheduling, and event delivery for an agent's triggers."""

import asyncio
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Iterable, Coroutine
from uuid import uuid4

from kohakuterrarium.core.config.foreign.parts import trigger_parts
from kohakuterrarium.modules.trigger.base import BaseTrigger, weak_reference
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.limits import limits_of
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.loop_steps import Tell, in_steps, part

logger = get_logger(__name__)

_vouch = deferred("kohakuterrarium.session.own.parts:vouch")

# Firings later than this threshold record scheduler backlog in the session.
SCHEDULE_DRIFT_THRESHOLD_S = 1.0

# Firings in a row without a wait after which a trigger is held to one per turn.
MAX_UNPACED_FIRINGS = 32
UNPACED_DELAY_S = 1.0
# A shorter interval begins anew after a restart, and is not written down each time.
SHORTEST_KEPT_SECONDS = 60.0

# In the metadata of a session: no clock wakes its creatures.
CLOCK_RESTS = "clock_rests"


@dataclass
class TriggerInfo:
    """Describe an active trigger and its lifecycle state."""

    trigger_id: str
    trigger_type: str
    running: bool
    created_at: datetime


def _wakes_by_itself(trigger: Any) -> bool:
    event_at = getattr(trigger, "event_at", None)
    return callable(event_at) and event_at(time.time()) is not None


class TriggerManager:
    """Own trigger instances, run loops, pause state, and event admission."""

    def __init__(
        self,
        process_event: Callable[..., Coroutine[Any, Any, None]],
        *,
        post_event: Callable[[Any], Any] | None = None,
        running_turn: Callable[[], asyncio.Future | None] = lambda: None,
    ) -> None:
        """``post_event`` queues an event at once and returns the future of its
        turn; without it every firing waits for ``process_event``.
        ``running_turn`` gives the end of the turn that runs now, if one does."""
        self._triggers: dict[str, BaseTrigger] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._created_at: dict[str, datetime] = {}
        # Those of the config, and which of them were taken away since.
        self._configured: set[str] = set()
        self._dropped: set[str] = set()
        # Whether what is there now comes from the session store.
        self._restoring = False
        self._process_event = process_event
        self._post_event = post_event
        self._running_turn = running_turn
        # Hears what the user has to know of a trigger from outside KT.
        self.tell_note: Tell | None = None
        # Observers receive each firing without participating in delivery.
        self.on_trigger_fired: Callable[[str, Any], None] | None = None
        # Pausing blocks loops before they consume another source event.
        self._resume_gate = asyncio.Event()
        self._resume_gate.set()
        # The agent attaches persistence after session initialization.
        self._session_store: Any = None
        # The store of a session that comes back, while it is not attached yet.
        self.returns_to: Any = None
        self._agent_name: str = ""
        # What a trigger has fired and no turn has taken yet, by trigger.
        self._fired: dict[str, Any] = {}
        # When the intervals end that ran in the session before, by trigger.
        self.ends_before: dict[str, float] = {}
        # Saved triggers that are not made here and stay in the session.
        self.only_kept: list[dict[str, Any]] = []
        self._host_agent_ref: Any = None
        # The engine sets this when a Terrarium hosts the agent.
        self._creature_id: str = ""

    @property
    def host_agent(self) -> Any:
        """The agent that owns this manager, or ``None`` when unset."""
        ref = self._host_agent_ref
        return ref() if ref is not None else None

    @property
    def host_agent_name(self) -> str:
        """The owning agent's name, preferring the session-attached name."""
        if self._agent_name:
            return self._agent_name
        config = getattr(self.host_agent, "config", None)
        return str(getattr(config, "name", "") or "")

    @property
    def host_creature_id(self) -> str:
        """The engine creature id, or the agent name for a solo agent."""
        return self._creature_id or self.host_agent_name

    def set_host_agent(self, agent: Any) -> None:
        """Record the owning agent and rebind every registered trigger."""
        self._host_agent_ref = weak_reference(agent)
        self.bind_hosts()

    def set_host_creature_id(self, creature_id: str) -> None:
        """Record the engine creature id and rebind every registered trigger."""
        self._creature_id = creature_id
        self.bind_hosts()

    def bind_hosts(self) -> None:
        """Tell every registered trigger its current host identity."""
        for trigger in self._triggers.values():
            self._bind_host(trigger)

    def _take_arrived(self, trigger: BaseTrigger) -> None:
        """Queue what a running ``trigger`` has received; also while triggers pause."""
        trigger_id = self._id_of(trigger)
        if self._post_event is not None and trigger.is_running and trigger_id:
            self._post_backlog(trigger_id, trigger)

    def _id_of(self, trigger: BaseTrigger) -> str:
        """The id under which ``trigger`` is registered now, or ""."""
        found = (key for key, value in self._triggers.items() if value is trigger)
        return next(found, "")

    def _bind_host(self, trigger: Any) -> None:
        if hasattr(trigger, "on_arrival"):
            trigger.on_arrival = self._take_arrived
        if hasattr(trigger, "on_interval"):
            trigger.on_interval = self.save_ends
        bind = getattr(trigger, "bind_host", None)
        if not callable(bind):
            return
        try:
            bind(self.host_creature_id, self.host_agent_name, self.host_agent)
        except Exception as e:
            logger.warning(
                "Trigger bind_host failed",
                trigger_type=type(trigger).__name__,
                error=str(e),
                exc_info=True,
            )

    def _go_on(self, trigger_id: str, trigger: BaseTrigger) -> None:
        """Have a trigger that starts go on with the interval of the run before."""
        ends = self.ends_before.pop(trigger_id, None)
        if ends is not None and hasattr(trigger, "go_on"):
            trigger.go_on(ends)

    def save_ends(self) -> None:
        """Keep in the session when each timer is due next."""
        if self._session_store is None:
            return
        ends = {
            trigger_id: trigger.ends
            for trigger_id, trigger in self._triggers.items()
            if getattr(trigger, "ends", None)
            and trigger.interval >= SHORTEST_KEPT_SECONDS
        }
        if not ends:
            return
        try:
            self._session_store.save_state(self._agent_name, timer_ends=ends)
        except Exception as e:
            logger.warning("Failed to save when timers end", error=str(e))

    def taken(self, events: Iterable[Any]) -> None:
        """A turn has put ``events`` into the conversation."""
        for trigger_id, fired in [*self._fired.items()]:
            if not any(event is fired for event in events):
                continue
            del self._fired[trigger_id]
            if (
                heard := getattr(self._triggers.get(trigger_id), "heard", None)
            ) is not None:
                heard()

    @contextmanager
    def restoring(self) -> Iterator[None]:
        """Take in the saved triggers inside of this block, which saves nothing itself."""
        self._restoring = True
        try:
            yield
        finally:
            self._restoring = False

    def configure(self, trigger_id: str, trigger: BaseTrigger) -> None:
        """Register a trigger that the config names; ``start_all`` starts it."""
        self._triggers[trigger_id] = trigger
        self._created_at[trigger_id] = datetime.now()
        self._configured.add(trigger_id)

    async def add(
        self,
        trigger: BaseTrigger,
        trigger_id: str | None = None,
        autostart: bool = True,
    ) -> str:
        """Register a trigger and optionally start its run loop immediately."""
        if trigger_id is None:
            trigger_id = f"trigger_{uuid4().hex[:8]}"

        if trigger_id in self._triggers:
            raise ValueError(f"Trigger already exists: {trigger_id}")

        self._triggers[trigger_id] = trigger
        self._created_at[trigger_id] = datetime.now()
        self._bind_host(trigger)

        self._go_on(trigger_id, trigger)
        if autostart:
            await trigger.start()
            task = asyncio.create_task(
                self._run_loop(trigger_id, trigger),
                name=f"trigger_{trigger_id}",
            )
            self._tasks[trigger_id] = task
            logger.info(
                "Trigger added and started",
                trigger_id=trigger_id,
                trigger_type=type(trigger).__name__,
            )

        if getattr(trigger, "resumable", False) and self._session_store:
            self._persist_resumable_triggers()
        else:
            logger.debug(
                "Trigger registered (not started)",
                trigger_id=trigger_id,
                trigger_type=type(trigger).__name__,
            )

        return trigger_id

    def _persist_resumable_triggers(self) -> None:
        """Snapshot every resumable trigger into the session store."""
        if self._session_store is None or self._restoring:
            return
        try:
            saved = [
                {
                    "trigger_id": tid,
                    "type": type(t).__name__,
                    "module": type(t).__module__,
                    "data": t.to_resume_dict(),
                }
                for tid, t in self._triggers.items()
                if getattr(t, "resumable", False)
            ]
            limited = limits_of(self.host_agent) is not None
            _vouch(self._session_store, trigger_parts(saved), limited=limited)
            self._session_store.save_state(
                self._agent_name,
                triggers=[
                    *saved,
                    *self.only_kept,
                    *({"trigger_id": tid, "dropped": True} for tid in self._dropped),
                ],
            )
        except Exception as e:
            logger.warning("Failed to save trigger state", error=str(e), exc_info=True)

    async def remove(self, trigger_id: str) -> bool:
        """Stop and remove a trigger, reporting whether it existed."""
        trigger = self._triggers.pop(trigger_id, None)
        if trigger is None:
            return False
        self._fired.pop(trigger_id, None)
        if trigger_id in self._configured:
            self._configured.discard(trigger_id)
            self._dropped.add(trigger_id)

        # Removal was decided above, so converge the persisted snapshot
        # BEFORE any cancellable await: if the caller is cancelled while
        # joining the run-loop task or stopping the trigger, memory and
        # disk must already agree or resume resurrects this trigger.
        self._persist_resumable_triggers()

        task = self._tasks.pop(trigger_id, None)
        if task and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception as e:
                logger.warning(
                    "Trigger task cleanup error", error=str(e), exc_info=True
                )

        # Removal was already decided; the stop hook is best-effort so a
        # failing custom trigger cannot leave runtime bookkeeping out of
        # sync with the (already rewritten) snapshot.
        try:
            await trigger.stop()
        except Exception as e:
            logger.warning(
                "Trigger stop failed during removal",
                trigger_id=trigger_id,
                error=str(e),
                exc_info=True,
            )
        self._created_at.pop(trigger_id, None)
        logger.info("Trigger removed", trigger_id=trigger_id)
        return True

    def get(self, trigger_id: str) -> TriggerInfo | None:
        """Get info about a trigger."""
        trigger = self._triggers.get(trigger_id)
        if trigger is None:
            return None
        return TriggerInfo(
            trigger_id=trigger_id,
            trigger_type=type(trigger).__name__,
            running=trigger.is_running,
            created_at=self._created_at.get(trigger_id, datetime.now()),
        )

    def sources(self) -> "list[BaseTrigger]":
        """The registered triggers themselves, also paused ones."""
        return [*self._triggers.values()]

    def by_id(self) -> "list[tuple[str, BaseTrigger]]":
        """The same, each with its id."""
        return [*self._triggers.items()]

    def list(self) -> list[TriggerInfo]:
        """List all active triggers."""
        return [
            TriggerInfo(
                trigger_id=tid,
                trigger_type=type(trigger).__name__,
                running=trigger.is_running,
                created_at=self._created_at.get(tid, datetime.now()),
            )
            for tid, trigger in self._triggers.items()
        ]

    @property
    def configured(self) -> frozenset[str]:
        """The ids of the triggers that the config names and nobody took away."""
        return frozenset(self._configured)

    @property
    def dropped(self) -> frozenset[str]:
        """The ids of the triggers of the config that were taken away since."""
        return frozenset(self._dropped)

    @property
    def clock_rests(self) -> bool:
        """Whether the session wants its creatures not to be woken by a clock."""
        store = self.returns_to if self._session_store is None else self._session_store
        meta = getattr(store, "meta", None)
        try:
            return meta is not None and bool(meta.get(CLOCK_RESTS))
        except Exception as e:
            # A store that is being closed.
            logger.debug("Session does not say whether its clock rests", error=str(e))
            return False

    def next_at(self, trigger: BaseTrigger) -> float | None:
        """When ``trigger`` wakes the creature next; None where no clock does."""
        told = getattr(trigger, "next_at", None)
        rests = self.clock_rests and _wakes_by_itself(trigger)
        return told() if callable(told) and not rests else None

    def clock_times(self) -> dict[str, float]:
        """When each trigger that goes by a clock is due, also while the clock rests."""
        clocks = [
            (k, one) for k, one in self._triggers.items() if _wakes_by_itself(one)
        ]
        times = {key: one.next_at() for key, one in clocks}
        return {key: at for key, at in times.items() if at is not None}

    def fire(self, trigger_id: str) -> None:
        """Send now what the clock of a trigger would send when it is due.

        Raises :class:`KeyError` for one that is not there or that only something
        outside KT can fire.
        """
        trigger = self._triggers[trigger_id]
        if not _wakes_by_itself(trigger):
            raise KeyError(trigger_id)
        event = trigger.event_at(trigger.next_at() or time.time())
        logger.info("Trigger fired by hand", trigger_id=trigger_id)
        self._post_firing(trigger_id, event)

    def get_trigger(self, trigger_id: str) -> BaseTrigger | None:
        """Get the raw trigger instance."""
        return self._triggers.get(trigger_id)

    def iter_triggers(self) -> tuple[BaseTrigger, ...]:
        """Every registered trigger instance, in registration order."""
        return tuple(self._triggers.values())

    async def start_all(self) -> None:
        """Start every registered trigger that lacks a run-loop task."""
        for trigger_id, trigger in list(self._triggers.items()):
            if trigger_id not in self._tasks:
                self._bind_host(trigger)
                self._go_on(trigger_id, trigger)
                await trigger.start()
                task = asyncio.create_task(
                    self._run_loop(trigger_id, trigger),
                    name=f"trigger_{trigger_id}",
                )
                self._tasks[trigger_id] = task

        count = len(self._triggers)
        if count:
            logger.info("Triggers started", count=count)

    async def stop_all(self) -> None:
        """Cancel all run loops, stop triggers, and clear registrations."""
        for task in self._tasks.values():
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks.values(), return_exceptions=True)
        for trigger in self._triggers.values():
            await trigger.stop()
        self._tasks.clear()
        self._triggers.clear()
        self._fired.clear()
        self._created_at.clear()
        logger.debug("All triggers stopped")

    def set_context_all(self, context: dict[str, Any]) -> None:
        """Update context on all triggers."""
        for trigger in self._triggers.values():
            try:
                trigger.set_context(context)
            except Exception as e:
                logger.warning(
                    "Trigger context update failed",
                    trigger=type(trigger).__name__,
                    error=str(e),
                )

    def suspend_all(self) -> None:
        """Pause trigger loops before their next source read.

        Source queues continue accumulating until ``resume_all`` releases the loops.
        """
        self._resume_gate.clear()

    def resume_all(self) -> None:
        """Release trigger run-loops suspended by :meth:`suspend_all`."""
        self._resume_gate.set()

    async def _run_loop(self, trigger_id: str, trigger: BaseTrigger) -> None:
        """Queue the trigger's events as they come.

        The loop goes on reading its source while a turn runs, unless the
        trigger ``waits_for_turn``. One that returned ``MAX_UNPACED_FIRINGS``
        events without ever waiting is paced by the turn as well.
        """
        unpaced = 0
        of = part(trigger_id, trigger, tell=self.tell_note)
        while trigger.is_running:
            try:
                # Gate before source consumption so pausing cannot lose an event.
                await self._resume_gate.wait()
                if not trigger.is_running:
                    break
                waited: list[bool] = []
                asyncio.get_running_loop().call_soon(waited.append, True)
                event = await in_steps(of, trigger.wait_for_trigger)
                unpaced = 0 if waited else unpaced + 1
                if event and self.clock_rests and _wakes_by_itself(trigger):
                    continue
                if event and getattr(trigger, "skip_busy", False):
                    if self._running_turn() is not None:
                        logger.info("Trigger left out in a turn", trigger_id=trigger_id)
                        continue
                if event:
                    trigger_id = self._id_of(trigger) or trigger_id
                    logger.info(
                        "Trigger fired",
                        trigger_id=trigger_id,
                        event_type=event.type,
                    )
                    # Record only material scheduling delays to avoid telemetry noise.
                    self._maybe_emit_schedule_drift(trigger_id, trigger, event)
                    if self._post_event is None:
                        self._sign(trigger_id, event)
                        self._fire_notification(trigger_id, event)
                        await self._process_event(event)
                        continue
                    self._fired[trigger_id] = event
                    turn_end = self._post_firing(trigger_id, event)
                    self._post_backlog(trigger_id, trigger)
                    if unpaced >= MAX_UNPACED_FIRINGS:
                        unpaced = 0
                        await (turn_end or asyncio.sleep(UNPACED_DELAY_S))
                    elif getattr(trigger, "waits_for_turn", False):
                        # Others wait for the end of a joined turn as well.
                        if end := turn_end or self._running_turn():
                            await asyncio.wait({end})
                elif not waited:
                    # One that returns nothing without waiting leaves time to the rest.
                    await asyncio.sleep(UNPACED_DELAY_S)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(
                    "Trigger error",
                    trigger_id=trigger_id,
                    error=str(e),
                )
                await asyncio.sleep(1.0)

    def _fire_notification(self, trigger_id: str, event: Any) -> None:
        """Fire the ``on_trigger_fired`` callback for one event."""
        if not self.on_trigger_fired:
            return
        try:
            self.on_trigger_fired(trigger_id, event)
        except Exception as e:
            logger.warning(
                "on_trigger_fired callback error",
                error=str(e),
                exc_info=True,
            )

    def _post_firing(self, trigger_id: str, event: Any) -> Any:
        """Announce one firing and put its event on the agent's queue.

        Returns the future of the turn the event opens, if there is one.
        """
        self._sign(trigger_id, event)
        self._fire_notification(trigger_id, event)
        return self._post_event(event)

    def _sign(self, trigger_id: str, event: Any) -> None:
        """Say above a trigger's own prompt that nobody typed it, and what fired."""
        prompt = getattr(self._triggers.get(trigger_id), "prompt", None)
        if prompt and event.prompt_override == prompt:
            by = f": {event.context['fired_by']}" if "fired_by" in event.context else ""
            event.prompt_override = f"[Trigger {trigger_id} fired{by}]\n{prompt}"

    def post_unread(self, trigger_id: str, events: Iterable[Any]) -> None:
        """Queue events that a trigger had received when it was taken away."""
        if self._post_event is None:
            return
        for event in events:
            self._post_firing(trigger_id, event)

    def _post_backlog(self, trigger_id: str, trigger: BaseTrigger) -> None:
        """Queue everything else the trigger's source already holds."""
        drain = getattr(trigger, "drain_ready", None)
        if not callable(drain):
            return
        try:
            backlog = drain()
        except Exception as e:
            logger.warning(
                "trigger drain_ready failed",
                trigger_id=trigger_id,
                error=str(e),
                exc_info=True,
            )
            return
        for event in backlog or ():
            self._maybe_emit_schedule_drift(trigger_id, trigger, event)
            self._post_firing(trigger_id, event)

    def _maybe_emit_schedule_drift(
        self, trigger_id: str, trigger: BaseTrigger, event: Any
    ) -> None:
        """Record material delay between a scheduled time and actual firing."""
        scheduled = getattr(event, "scheduled_at", None)
        if scheduled is None:
            scheduled = getattr(event, "context", None)
            if isinstance(scheduled, dict):
                scheduled = scheduled.get("scheduled_at")
        if not isinstance(scheduled, (int, float)):
            return
        drift_s = time.time() - float(scheduled)
        if drift_s < SCHEDULE_DRIFT_THRESHOLD_S:
            return
        store = self._session_store
        if store is None:
            return
        args = (
            self._agent_name or "agent",
            "schedule_drift",
            {
                "trigger_id": trigger_id,
                "trigger_name": type(trigger).__name__,
                "drift_ms": drift_s * 1000.0,
            },
        )

        def report_result(future) -> None:
            try:
                future.result()
            except Exception as e:
                logger.warning(
                    "schedule_drift emit failed", error=str(e), exc_info=True
                )

        try:
            submit = getattr(store, "submit", None)
            if callable(submit):
                submit(store.append_event, *args).add_done_callback(report_result)
            else:
                store.append_event(*args)
        except Exception as e:
            logger.warning("schedule_drift emit failed", error=str(e), exc_info=True)
