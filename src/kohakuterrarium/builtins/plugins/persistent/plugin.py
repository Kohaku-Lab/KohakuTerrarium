"""``persistent``: a mode that keeps an agent on its task until the task is done.

``/persistent on`` switches it on for one creature. While on, the agent may
schedule its own wakes with ``wake_later``; the plugin wakes it at a fixed
interval when background work is running with no wake scheduled, and asks it
once whether the task is finished when a turn ends with nothing pending.
"""

import asyncio
import time
from collections import deque
from typing import Any
from uuid import uuid4
from collections.abc import Callable

from kohakuterrarium.builtins.command_words import ENGLISH, Say
from kohakuterrarium.builtins.plugins.persistent.command import PersistentCommand
from kohakuterrarium.builtins.plugins.persistent.hint import (
    INSTRUCTIONS,
    runtime_hint,
    status_text,
    wake_message,
)
from kohakuterrarium.builtins.plugins.persistent.state import (
    CONFIRM,
    FALLBACK,
    WAKE,
    PersistentState,
    Wake,
)
from kohakuterrarium.builtins.plugins.persistent.tool import TOOL_NAME, WakeLaterTool
from kohakuterrarium.core.events import EventNotice, EventType, TriggerEvent
from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginContext,
    ToolVisibility,
)
from kohakuterrarium.modules.tool.base import BaseTool
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.clock import LOOK_AGAIN_S

logger = get_logger(__name__)

STATE_KEY = "state"
PIN_KEY = "persistent.status"
# Context key marking a wake event with its kind.
WAKE_CONTEXT_KEY = "persistent_wake"
FALLBACK_WAKE_S = 30 * 60
# How often a due wake rechecks an agent that is still in a turn.
BUSY_POLL_S = 0.5


class PersistentPlugin(BasePlugin):
    """Persistent mode for one creature: its switch, its wakes and its scheduler."""

    name = "persistent"
    listed = False
    description = (
        "Persistent mode: /persistent on keeps the agent working, waking itself "
        "as needed, until the task is done."
    )
    priority = 50
    # A task goes on in one creature.
    not_for_buds = frozenset({STATE_KEY})

    def __init__(
        self,
        *,
        clock: Callable[[], float] = time.time,
        fallback_s: float = FALLBACK_WAKE_S,
        busy_poll_s: float = BUSY_POLL_S,
        options: dict[str, Any] | None = None,
        **_extra: Any,
    ) -> None:
        super().__init__()
        self._clock = clock
        self._fallback_s = fallback_s
        self._busy_poll_s = busy_poll_s
        self._context: PluginContext | None = None
        self._store: Any = None
        self._state = PersistentState()
        self._changed = asyncio.Event()
        self._scheduler: asyncio.Task | None = None
        self._turn_kind = ""
        self._turn_tool_calls = 0
        # The last wakes given to the agent, by the id of their event.
        self._delivered: deque[tuple[str, list[Wake]]] = deque(maxlen=32)
        self._tool = WakeLaterTool(self)

    @property
    def state(self) -> PersistentState:
        return self._state

    # ── lifecycle ────────────────────────────────────────────────────

    async def on_load(self, context: PluginContext) -> None:
        self._context = context
        self._store = None
        self._adopt_store()
        self._sync_scheduler()
        idle = getattr(self._agent(), "idle_compaction", None)
        if idle is not None:
            idle.wakes[self.name] = self._wakes_at

    async def on_agent_start(self) -> None:
        self._adopt_store()
        self._sync_scheduler()

    async def on_session_attach(self) -> None:
        self._adopt_store()
        self._sync_scheduler()

    async def on_agent_stop(self) -> None:
        self._stop_scheduler()

    async def on_unload(self) -> None:
        self._stop_scheduler()

    def on_disable(self) -> None:
        self._stop_scheduler()

    # ── contributions ────────────────────────────────────────────────

    def contribute_tools(self) -> list[BaseTool]:
        return [self._tool]

    def contribute_user_commands(self) -> dict[str, Any]:
        return {"persistent": PersistentCommand(self)}

    def get_prompt_content(self, context: PluginContext) -> str | None:
        self._adopt_store(refresh=False)
        return INSTRUCTIONS if self._state.on else None

    def get_tool_visibility(self, context: PluginContext) -> ToolVisibility | None:
        self._adopt_store(refresh=False)
        if self._state.on:
            return None
        return ToolVisibility(hidden_tools=frozenset({TOOL_NAME}))

    # ── the user's switch ────────────────────────────────────────────

    def set_mode(self, on: bool, say: Say = ENGLISH) -> str:
        """Switch the mode and return the line shown to the user."""
        self._adopt_store()
        state = self._state
        if on == state.on:
            return self.status(say)
        now = self._clock()
        self._delivered.clear()
        if on:
            self._state = PersistentState(on=True, since=now, last_turn_end=now)
        else:
            self._state = PersistentState()
            if self._context is not None:
                self._context.unpin_message(PIN_KEY)
        self._save()
        self._refresh_prompt()
        self._sync_scheduler()
        logger.info("Persistent mode switched", persistent_on=on)
        return self.status(say)

    def status(self, say: Say = ENGLISH) -> str:
        self._adopt_store()
        return status_text(self._state, self._clock(), say)

    # ── the agent's wakes ────────────────────────────────────────────

    def schedule_wake(self, seconds: float, note: str) -> tuple[Wake, int]:
        """Add one wake ``seconds`` from now; returns it and the pending count."""
        self._adopt_store()
        state = self._state
        if not state.on:
            raise RuntimeError("Persistent mode is off; the user turns it on.")
        now = self._clock()
        wake = Wake(
            wake_id=f"wake_{uuid4().hex[:8]}", due=now + seconds, note=note, created=now
        )
        state.wakes.append(wake)
        state.clear_check()
        self._save()
        self._changed.set()
        return wake, len(state.wakes)

    # ── turn observation ─────────────────────────────────────────────

    async def on_event(self, event: Any) -> None:
        self._turn_kind = str((event.context or {}).get(WAKE_CONTEXT_KEY, ""))
        self._turn_tool_calls = 0
        self._adopt_store()
        state = self._state
        if not state.on:
            return
        state.clear_check()
        if event.type == EventType.USER_INPUT:
            state.paused = False
        self._save()
        self._changed.set()

    async def pre_tool_execute(self, args: dict, **kwargs) -> dict | None:
        self._turn_tool_calls += 1
        return None

    async def pre_subagent_run(self, task: str, **kwargs) -> str | None:
        self._turn_tool_calls += 1
        return None

    async def on_turn_end(self, event: Any, interrupted: bool) -> None:
        self._adopt_store()
        state = self._state
        if not state.on:
            return
        now = self._clock()
        state.last_turn_end = now
        state.clear_check()
        if interrupted or (event.context or {}).get("turn_stopped"):
            self._pause()
        elif state.wakes:
            pass
        elif self._running_jobs():
            state.check_kind, state.check_due = FALLBACK, now + self._fallback_s
        elif self._turn_kind == CONFIRM and self._turn_tool_calls == 0:
            logger.info("Persistent agent reports nothing left to do")
        else:
            state.check_kind, state.check_due = CONFIRM, now
        self._save()
        self._changed.set()

    async def on_interrupt(self) -> None:
        state = self._state
        # An interrupted turn pauses the mode itself when it ends.
        if not state.on or state.paused or self._in_turn():
            return
        self._pause()
        self._save()
        self._changed.set()

    def _pause(self) -> None:
        """Hold every wake until the user's next message, queued ones included."""
        state = self._state
        state.paused = True
        agent = self._agent()
        for event_id, wakes in self._delivered:
            if agent is not None and agent.withdraw_queued(event_id):
                state.wakes.extend(wakes)
        self._delivered.clear()

    async def on_compact_end(self, summary: str, messages_removed: int) -> None:
        state = self._state
        if not state.on or self._context is None:
            return
        now = self._clock()
        self._context.pin_message(
            PIN_KEY,
            "user",
            "Persistent mode status when the context was compacted:\n"
            + runtime_hint(state, self._running_jobs(), now),
        )

    # ── scheduler ────────────────────────────────────────────────────

    def _adopt_store(self, *, refresh: bool = True) -> None:
        """Take up a session store attached since the last look.

        A store that already holds this plugin's state replaces the state in
        memory; an empty one receives it.
        """
        store = self._context.session_store if self._context is not None else None
        if store is self._store:
            return
        self._store = store
        if store is None:
            return
        saved = self._context.get_state(STATE_KEY)
        if saved is None:
            if self._state.on:
                self._save()
            return
        was_on = self._state.on
        self._state = PersistentState.from_dict(saved)
        self._sync_scheduler()
        if refresh and self._state.on != was_on:
            self._refresh_prompt()

    def _sync_scheduler(self) -> None:
        """Run the scheduler exactly while the mode is on and a loop is running."""
        if not self._state.on:
            self._stop_scheduler()
            return
        if self._scheduler is not None and not self._scheduler.done():
            self._changed.set()
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            self._scheduler = None
            return
        self._scheduler = loop.create_task(self._run(), name="persistent_scheduler")

    def _stop_scheduler(self) -> None:
        if self._scheduler is not None:
            self._scheduler.cancel()
            self._scheduler = None

    def _next_delay(self) -> float | None:
        state = self._state
        if not state.on or state.paused:
            return None
        due = state.next_due()
        return None if due is None else max(0.0, due - self._clock())

    def _wakes_at(self) -> float | None:
        """When the scheduler wakes the agent next; None while nothing is planned."""
        delay = None if self._scheduler is None else self._next_delay()
        return None if delay is None else self._clock() + delay

    async def _run(self) -> None:
        """Sleep until something is due, then queue it for the agent.

        A wake is queued when it is due, also during a turn; a check only makes
        sense for an idle agent and waits for one.
        """
        while True:
            self._changed.clear()
            delay = self._next_delay()
            if delay:
                # In short steps, for the clock may be set and the computer may sleep.
                delay = min(delay, LOOK_AGAIN_S)
            try:
                await asyncio.wait_for(self._changed.wait(), timeout=delay)
                continue
            except asyncio.TimeoutError:
                if self._next_delay() != 0:
                    continue
            if self._busy() and not self._takes_wake():
                await asyncio.sleep(self._busy_poll_s)
                continue
            try:
                self._deliver_due()
            except Exception as e:
                logger.error("Persistent wake failed", error=str(e), exc_info=True)
                await asyncio.sleep(self._busy_poll_s)

    def _deliver_due(self) -> None:
        state = self._state
        now = self._clock()
        due = sorted(
            (wake for wake in state.wakes if wake.due <= now), key=lambda w: w.due
        )
        if due:
            kind = WAKE
            state.wakes = [wake for wake in state.wakes if wake.due > now]
        elif state.check_kind and state.check_due <= now:
            kind = state.check_kind
        else:
            return
        state.clear_check()
        text = wake_message(
            kind, due, state, self._running_jobs(), now, self._fallback_s
        )
        self._save()
        event_id = f"persistent_{uuid4().hex[:8]}"
        self._delivered.append((event_id, due))
        self._inject(kind, text, event_id)

    def _inject(self, kind: str, text: str, event_id: str) -> None:
        agent = self._agent()
        event = TriggerEvent(
            type=EventType.TIMER,
            content=text,
            context={
                "trigger": "persistent",
                WAKE_CONTEXT_KEY: kind,
                "correlation_id": event_id,
            },
            notice=EventNotice(
                "trigger_fired",
                f"[persistent] {kind}",
                {
                    "trigger_id": "persistent",
                    "event_type": EventType.TIMER,
                    "content": text,
                },
            ),
        )
        agent.post_event(event)
        logger.info("Persistent wake delivered", wake_kind=kind)

    # ── host access ──────────────────────────────────────────────────

    def _agent(self) -> Any:
        return self._context.host_agent if self._context is not None else None

    def _busy(self) -> bool:
        """Whether the agent cannot take a wake now: absent, stopped or in a turn."""
        agent = self._agent()
        if agent is None or not getattr(agent, "_running", False):
            return True
        return self._in_turn()

    def _takes_wake(self) -> bool:
        """Whether a scheduled wake is due that the running turn can take."""
        agent = self._agent()
        if agent is None or not getattr(agent, "_running", False):
            return False
        now = self._clock()
        return any(wake.due <= now for wake in self._state.wakes)

    def _in_turn(self) -> bool:
        lock = getattr(self._agent(), "_processing_lock", None)
        return bool(lock is not None and lock.locked())

    def _running_jobs(self) -> list[Any]:
        agent = self._agent()
        jobs: list[Any] = []
        for owner in (
            getattr(agent, "executor", None),
            getattr(agent, "subagent_manager", None),
        ):
            probe = getattr(owner, "get_running_jobs", None)
            if callable(probe):
                jobs.extend(probe())
        return jobs

    def _refresh_prompt(self) -> None:
        refresh = getattr(self._agent(), "refresh_system_prompt", None)
        if callable(refresh):
            refresh()

    def _save(self) -> None:
        if self._context is not None:
            self._context.set_state(STATE_KEY, self._state.to_dict())
