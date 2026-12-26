"""Per-store summary refresher driven by the store's recorded events.

A ``processing_end`` or ``compact_complete`` event schedules one refresh on
the event loop; refreshes for a store run one at a time and coalesce, so a
slow model call never queues a backlog and never blocks a turn.
"""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.session.store.events.carried import is_carried
from kohakuterrarium.session.store.events.discovery import is_beside
from kohakuterrarium.studio.identity.session_summary import (
    SummarySettings,
    settings_now,
)
from kohakuterrarium.studio.sessions.summary.side import summarize_side
from kohakuterrarium.studio.sessions.summary.writer import (
    COMPACTED,
    TURN,
    summarize,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# So long a request that is given up has to say what it used.
END_SECONDS = 2.0
_TRIGGERS = {"processing_end": TURN, "compact_complete": COMPACTED}


def event_agent(key: str) -> str:
    """The agent namespace of an event key ``<agent>:e<seq>``."""
    return key.rsplit(":e", 1)[0] if ":e" in key else key


class SummaryHook:
    """Keeps one store's ``meta["summary"]`` fresh while the session runs.

    ``llm_for(agent, settings)`` returns the provider for the ``llm`` source,
    or None, and ``count(agent, llm)`` counts what the last answer of ``llm`` used.
    ``written()`` hears of each new summary.
    ``idle()`` waits for the current refresh chain to finish.
    """

    def __init__(
        self,
        store: Any,
        *,
        loop: asyncio.AbstractEventLoop,
        llm_for: Callable[[str, SummarySettings], Any],
        settings: Callable[[], SummarySettings] | None = None,
        count: Callable[[str, Any], None] | None = None,
        written: Callable[[], None] = lambda: None,
    ) -> None:
        self._store = store
        self._loop = loop
        self._llm_for = llm_for
        self._settings = settings
        self._written = written
        self.count = count or (lambda _agent, _llm: None)
        self._wanted: dict[str, dict[str, Any]] = {}
        self._task: asyncio.Task | None = None
        self._refresh_lock = asyncio.Lock()
        self._side_wanted: dict[tuple[str, str], dict] = {}
        self._side_tasks: dict[tuple[str, str], asyncio.Task] = {}
        self._attached = True
        store.subscribe(self._on_event)
        store._companion_closers.append(self.detach)
        store.register_work_ender(self.end)

    @property
    def llm_for(self) -> Callable[[str, SummarySettings], Any]:
        return self._llm_for

    def _on_event(self, key: str, data: dict) -> None:
        if is_beside(key):
            return
        if (data or {}).get("type") in {"btw_result", "activity:btw_result"}:
            if self._attached:
                try:
                    self._loop.call_soon_threadsafe(
                        self.request_side, event_agent(key), dict(data)
                    )
                except RuntimeError:
                    self.detach()
            return
        reason = _TRIGGERS.get((data or {}).get("type"))
        if reason is None or is_carried(data) or not self._attached:
            return
        request = {
            "reason": reason,
            "agent": event_agent(key),
            "compaction": str(data.get("summary") or ""),
            "turns": 1 if reason == TURN else 0,
        }
        try:
            self._loop.call_soon_threadsafe(self.request, request)
        except RuntimeError:
            self.detach()

    def request(self, request: dict[str, Any]) -> None:
        """Queue a refresh for one agent, merging into its pending request.

        Merging sums the turns, keeps the latest compaction text, and keeps a
        compaction reason over a turn reason.
        """
        if not self._attached:
            return
        pending = self._wanted.get(request["agent"])
        if pending is not None:
            request = {
                "agent": request["agent"],
                "reason": (
                    request["reason"]
                    if pending["reason"] == TURN
                    else pending["reason"]
                ),
                "compaction": request["compaction"] or pending["compaction"],
                "turns": request["turns"] + pending["turns"],
            }
        self._wanted[request["agent"]] = request
        if self._task is None or self._task.done():
            self._task = self._loop.create_task(self._drain())

    async def _current_settings(self) -> SummarySettings:
        return self._settings() if self._settings else await settings_now()

    async def _drain(self) -> None:
        while self._wanted and self._attached:
            agent = next(iter(self._wanted))
            request = self._wanted.pop(agent)
            settings = await self._current_settings()
            try:
                async with self._refresh_lock:
                    record = await summarize(
                        self._store,
                        settings,
                        llm_factory=lambda: self._llm_for(agent, settings),
                        reason=request["reason"],
                        agent=agent,
                        compaction=request["compaction"],
                        new_turns=request["turns"],
                        count=lambda llm: self.count(agent, llm),
                    )
                if record is not None:
                    self._written()
            except Exception as exc:  # noqa: BLE001 - summaries are best-effort
                self._tell_failed("session summary refresh failed", exc)

    def request_side(self, parent: str, event: dict) -> None:
        """Coalesce side results per parent/job independently of parent summaries."""
        if (
            not self._attached
            or event.get("audience") != "user"
            or not isinstance(event.get("job_id"), str)
            or not event["job_id"]
            or not isinstance(event.get("name"), str)
            or not event["name"]
            or type(event.get("run")) is not int
            or event["run"] < 0
            or type(event.get("side_turn", 1)) is not int
            or event.get("side_turn", 1) < 1
        ):
            return
        key = (parent, event["job_id"])
        pending = self._side_wanted.get(key)
        if pending is None or event.get("side_turn", 1) >= pending.get("side_turn", 1):
            self._side_wanted[key] = event
        if key not in self._side_tasks:
            self._side_tasks[key] = self._loop.create_task(self._drain_side(key))

    async def _drain_side(self, key: tuple[str, str]) -> None:
        parent, _ = key
        try:
            while key in self._side_wanted and self._attached:
                event = self._side_wanted.pop(key)
                try:
                    settings = await self._current_settings()
                    async with self._refresh_lock:
                        await summarize_side(
                            self._store,
                            settings,
                            parent=parent,
                            event=event,
                            llm_factory=lambda: self._llm_for(parent, settings),
                            count=lambda llm: self.count(parent, llm),
                        )
                except Exception as exc:  # noqa: BLE001
                    self._tell_failed("side summary refresh failed", exc)
        finally:
            self._side_tasks.pop(key, None)

    def _tell_failed(self, what: str, exc: Exception) -> None:
        """Log a refresh that failed; a session that is closed or deleted needs none."""
        if not self._store.closed:
            logger.warning(what, error=str(exc))

    def _running(self) -> list[asyncio.Task]:
        tasks = [*self._side_tasks.values()]
        if self._task is not None and not self._task.done():
            tasks.append(self._task)
        return tasks

    async def idle(self) -> None:
        while tasks := self._running():
            await asyncio.gather(*(asyncio.shield(task) for task in tasks))

    async def end(self) -> None:
        """Take no more requests and give up the one under way; what it used counts."""
        self.detach()
        if tasks := self._running():
            for task in tasks:
                task.cancel()
            await asyncio.wait(tasks, timeout=END_SECONDS)

    def detach(self) -> None:
        if not self._attached:
            return
        self._attached = False
        self._wanted.clear()
        self._side_wanted.clear()
        try:
            self._store.unsubscribe(self._on_event)
        except Exception:  # noqa: BLE001
            pass
