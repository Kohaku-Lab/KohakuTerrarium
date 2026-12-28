"""Long-lived, addressable, two-way UI objects on the output bus.

A widget is opened by a tool or plugin through :class:`WidgetService`, drawn
by a renderer the attached outputs support, updated at any time, and sends
messages back. A message resolves a waiting consumer, or reaches the agent as
a ``widget_event`` trigger, or is dropped.
"""

import asyncio
import json
import re
import secrets
import time
import weakref
from collections import deque
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.errors import RendererUnavailable
from kohakuterrarium.modules.output.event import OutputEvent, Surface
from kohakuterrarium.modules.output.questions.deeds import approval_question
from kohakuterrarium.modules.output.questions.model import split_version_id
from kohakuterrarium.modules.output.widgets.legacy import (
    LEGACY_KINDS,
    LegacyWidgetsMixin,
    nobody_answered,
)
from kohakuterrarium.modules.output.widgets.page_notice import page_notice
from kohakuterrarium.modules.output.widgets.question import summarize_question
from kohakuterrarium.session.pearls.record import is_return
from kohakuterrarium.session.store.events.carried import is_repeated
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.work_clock import waiting_for_person

logger = get_logger(__name__)

MAX_MESSAGE_BYTES = 16 * 1024
MAX_STATE_BYTES = 64 * 1024
MESSAGE_BURST = 10
MESSAGE_WINDOW_S = 10.0
MAX_RECORDS = 2048
# So many messages are known again when a client sends them a second time.
MAX_TAKEN = 512
ASK_CLOSE_BOUND_S = 5.0

_clock = time.monotonic

MESSAGE_NAME = re.compile(r"[A-Za-z0-9_.:-]{1,64}")

Origin = Literal["renderer", "app"]
Routing = Literal["agent", "drop"]

WIDGET_EVENT_TYPES = frozenset(
    {"widget", "widget_close", "widget_state", "widget_message"}
)


@dataclass(frozen=True)
class WidgetMessage:
    """One message a rendered widget sends back."""

    widget_id: str
    name: str
    data: dict[str, Any] = field(default_factory=dict)
    origin: Origin = "renderer"
    user: str | None = None
    # When its client sent it; 0 when it did not say.
    ts: float = 0.0
    # The client's own id of it: with one it is taken once.
    message_id: str = ""


@dataclass
class WidgetRecord:
    """What the backend knows about one widget."""

    widget_id: str
    renderer: str
    version: int = 1
    title: str = ""
    surface: Surface = "chat"
    routing: Routing = "agent"
    interactive: bool = True
    state: dict[str, Any] = field(default_factory=dict)
    closed: bool = False
    legacy: str | None = None
    spec: Any = None
    recent: deque = field(default_factory=deque)
    consumers: list["_Consumer"] = field(default_factory=list)


@dataclass
class _Consumer:
    """A waiter or a message stream registered on one widget."""

    names: frozenset[str] | None
    queue: asyncio.Queue
    once: bool
    # Whether a person has to answer, not the page by itself.
    of_person: bool = True

    def accepts(self, name: str) -> bool:
        return self.names is None or name in self.names

    def take_ready(self) -> "WidgetMessage | None":
        """A message already delivered to this consumer, or ``None``."""
        try:
            return self.queue.get_nowait()
        except asyncio.QueueEmpty:
            return None


def state_fits(state: dict[str, Any]) -> bool:
    """Whether a widget can keep ``state``."""
    return _json_size(state) <= MAX_STATE_BYTES


def _json_size(value: Any) -> int:
    try:
        return len(json.dumps(value, ensure_ascii=False, default=str))
    except (TypeError, ValueError):
        return MAX_STATE_BYTES + 1


def _escape_markup(text: str) -> str:
    """Escape ``<`` and ``>`` so widget text cannot open or close a block."""
    return text.replace("<", "\\u003c").replace(">", "\\u003e")


class WidgetRegistry:
    """Per-creature map of widget id to :class:`WidgetRecord`."""

    def __init__(self) -> None:
        self._records: dict[str, WidgetRecord] = {}

    def get(self, widget_id: str) -> WidgetRecord | None:
        return self._records.get(widget_id)

    def add(self, record: WidgetRecord) -> None:
        self._records[record.widget_id] = record
        if len(self._records) > MAX_RECORDS:
            self._evict()

    def _evict(self) -> None:
        """Drop the oldest finished records: closed widgets, then legacy kinds."""
        for finished in (
            lambda r: r.closed,
            lambda r: r.legacy is not None and not r.interactive,
        ):
            for wid in [w for w, r in self._records.items() if finished(r)]:
                if len(self._records) <= MAX_RECORDS:
                    return
                if not self._records[wid].consumers:
                    del self._records[wid]

    def waiting(self) -> list[WidgetRecord]:
        """The open widgets whose sender waits for a person's message, oldest first."""
        return [
            record
            for record in self._records.copy().values()
            if not record.closed
            and any(c.once and c.of_person for c in record.consumers)
        ]

    def __contains__(self, widget_id: object) -> bool:
        return widget_id in self._records

    def __len__(self) -> int:
        return len(self._records)

    def restore(self, events: list[dict]) -> int:
        """Rebuild records from recorded session events; return how many were added.

        Ids already present are left as they are.
        """
        restored: dict[str, WidgetRecord] = {}
        for evt in events:
            if is_return(evt) and evt.get("pearl_id") in restored:
                restored[evt["pearl_id"]].closed = False
                continue
            wid = evt.get("widget_id")
            if not isinstance(wid, str) or (wid in self._records):
                continue
            if wid in restored and is_repeated(evt):
                continue
            match evt.get("type"):
                case "widget":
                    renderer = str(evt.get("renderer") or "")
                    restored[wid] = WidgetRecord(
                        widget_id=wid,
                        renderer=renderer,
                        legacy=LEGACY_KINDS.get(renderer),
                        version=int(evt.get("version") or 1),
                        title=str(evt.get("title") or ""),
                        surface=evt.get("surface") or "chat",
                        routing=evt.get("routing") or "agent",
                        interactive=bool(evt.get("interactive", True)),
                        state=dict(evt.get("state") or {}),
                    )
                case "widget_update" if wid in restored:
                    patch = evt.get("patch") or {}
                    if isinstance(patch.get("state"), dict):
                        restored[wid].state.update(patch["state"])
                    if patch.get("title"):
                        restored[wid].title = str(patch["title"])
                case "widget_state" if wid in restored:
                    if isinstance(evt.get("state"), dict):
                        restored[wid].state = dict(evt["state"])
                case "widget_close" if wid in restored:
                    restored[wid].closed = True
        self._records.update(restored)
        return len(restored)


class WidgetHandle:
    """Tool- and plugin-side handle on one open widget."""

    def __init__(self, service: "WidgetService", widget_id: str) -> None:
        self._service = service
        self.id = widget_id

    @property
    def state(self) -> dict[str, Any]:
        record = self._service.registry.get(self.id)
        return dict(record.state) if record else {}

    @property
    def closed(self) -> bool:
        record = self._service.registry.get(self.id)
        return record is None or record.closed

    async def update(
        self,
        *,
        spec: Any = None,
        state: dict[str, Any] | None = None,
        title: str | None = None,
        fallback: str | None = None,
    ) -> None:
        """Replace the spec and/or merge state into the rendered widget."""
        await self._service.update(
            self.id, spec=spec, state=state, title=title, fallback=fallback
        )

    async def close(self) -> None:
        """Mark the widget inactive; it accepts no more messages."""
        await self._service.close(self.id)

    async def wait(
        self, names: set[str] | None = None, timeout_s: float | None = None
    ) -> WidgetMessage | None:
        """Return the next message whose name is in ``names``.

        ``None`` on timeout or when the widget is (or becomes) closed.
        """
        if self.closed:
            return None
        consumer = self._service._add_consumer(self.id, names, once=True)
        try:
            await self._service._set_awaiting(self.id, True)
            with waiting_for_person(self._service.attended):
                return await asyncio.wait_for(consumer.queue.get(), timeout=timeout_s)
        except asyncio.TimeoutError:
            return consumer.take_ready()
        finally:
            self._service._remove_consumer(self.id, consumer)
            await self._service._set_awaiting(self.id, False)

    async def messages(
        self, names: set[str] | None = None
    ) -> AsyncIterator[WidgetMessage]:
        """Yield every accepted message until the widget closes."""
        if self.closed:
            return
        consumer = self._service._add_consumer(self.id, names, once=False)
        try:
            while True:
                msg = await consumer.queue.get()
                if msg is None:
                    return
                yield msg
        finally:
            self._service._remove_consumer(self.id, consumer)


class WidgetService(LegacyWidgetsMixin):
    """Open widgets on a router and route what they send back."""

    _record_type = WidgetRecord

    def __init__(self, router: Any) -> None:
        self._router = router
        self.registry = WidgetRegistry()
        self._init_legacy()
        self._agent_ref: Callable[[], Any] | None = None
        self._restored_from: int | None = None
        self._tasks: set[asyncio.Task] = set()
        # Sends the newest state of a client to the outputs, the session among them.
        self.sending_state: asyncio.Task | None = None
        # The messages that came with an id, and what became of them.
        self._taken: dict[str, str] = {}

    def bind_agent(self, agent: Any) -> None:
        """Route unclaimed messages to ``agent`` and restore from its session."""
        try:
            self._agent_ref = weakref.ref(agent)
        except TypeError:
            self._agent_ref = lambda: agent

    @property
    def agent(self) -> Any:
        return self._agent_ref() if self._agent_ref else None

    @property
    def attended(self) -> bool:
        """Whether a person can answer what these widgets ask."""
        return bool(getattr(self._router, "attended", False))

    def open_asks(self) -> list[str]:
        """The ids of all questions that something here waits on, the oldest first."""
        replies = self.pending_replies.copy().items()
        ids = [event_id for event_id, reply in replies if not reply.done()]
        ids += [record.widget_id for record in self.registry.waiting()]
        return list(dict.fromkeys(ids))

    def has_pending_reply(self) -> bool:
        return bool(self.open_asks())

    def waited_for(self) -> set[str]:
        """The ids of the widgets that a tool or plugin here waits on."""
        asked = {record.widget_id for record in self.registry.waiting()}
        return asked | set(self.pending_replies.copy())

    def pending_question(self) -> dict[str, Any] | None:
        """The oldest question that waits for the user, in short, with the
        ``count`` of all that wait, or ``None``."""
        ids = self.open_asks()
        for widget_id in ids:
            record = self.registry.get(widget_id)
            if record is not None:
                question = summarize_question(widget_id, record.spec, record.title)
                return {**question, "count": len(ids)}
        return None

    def unanswered(self) -> str:
        """What to say of a waiting question that nobody is here to answer, or ``""``."""
        question = None if self.attended else self.pending_question()
        if question is None:
            return ""
        asked = self.registry.get(question["id"]).spec if question["tool"] else None
        return nobody_answered(approval_question(asked) if asked else question["text"])

    async def open(
        self,
        renderer: str,
        spec: Any,
        *,
        state: dict[str, Any] | None = None,
        title: str = "",
        surface: Surface = "chat",
        fallback: str = "",
        routing: Routing = "agent",
        version: int = 1,
        interactive: bool = True,
        unseen: bool = False,
    ) -> WidgetHandle:
        """Emit a new widget and return its handle.

        Raises :class:`RendererUnavailable` when no attached output reports
        ``renderer`` at ``version`` or higher, unless it may stay ``unseen``
        until a client that draws it reads the session. Cancelled while
        emitting, the widget is closed.
        """
        record, event = self._new_widget(
            renderer,
            spec,
            state=state,
            title=title,
            surface=surface,
            fallback=fallback,
            routing=routing,
            version=version,
            interactive=interactive,
            unseen=unseen,
        )
        try:
            await self._router.emit_widget(event)
        except asyncio.CancelledError:
            self._begin_close(record)
            raise
        return WidgetHandle(self, record.widget_id)

    async def ask(
        self,
        renderer: str,
        spec: Any,
        *,
        names: set[str] | None,
        timeout_s: float | None,
        of_person: bool = True,
        **open_options: Any,
    ) -> WidgetMessage | None:
        """Open a widget, return its first message named in ``names``, and close it.

        The waiter exists before the widget is emitted, so an immediate answer
        is kept. ``None`` on timeout or when the widget closes. The widget is
        closed on every exit; the close runs to its end in a held task, which
        this call waits for up to ``ASK_CLOSE_BOUND_S``. Without ``of_person`` the
        page answers by itself, and nobody is told that something waits for them. Takes
        the options of :meth:`open` and raises what it raises.
        """
        record, event = self._new_widget(renderer, spec, **open_options)
        if of_person:
            event.payload["asks"] = True
        widget_id = record.widget_id
        consumer = self._add_consumer(widget_id, names, once=True, of_person=of_person)
        try:
            await self._router.emit_widget(event)
            if of_person and consumer.queue.empty():
                await self._set_awaiting(widget_id, True)
            with waiting_for_person(of_person and self.attended):
                return await asyncio.wait_for(consumer.queue.get(), timeout=timeout_s)
        except asyncio.TimeoutError:
            return consumer.take_ready()
        finally:
            self._remove_consumer(widget_id, consumer)
            closing = self._begin_close(record)
            if closing is not None:
                await self._await_close(closing)

    def _new_widget(
        self,
        renderer: str,
        spec: Any,
        *,
        state: dict[str, Any] | None = None,
        title: str = "",
        surface: Surface = "chat",
        fallback: str = "",
        routing: Routing = "agent",
        version: int = 1,
        interactive: bool = True,
        unseen: bool = False,
    ) -> tuple[WidgetRecord, OutputEvent]:
        """Register a widget record and build the event that opens it."""
        supported = self._router.ui_renderers().get(renderer, 0)
        if supported < version and not unseen:
            raise RendererUnavailable(
                f"no attached output renders {renderer!r} v{version}"
            )
        state = dict(state or {})
        if _json_size(state) > MAX_STATE_BYTES:
            raise ValueError(f"widget state exceeds {MAX_STATE_BYTES} bytes")
        widget_id = f"w_{secrets.token_hex(6)}"
        self.registry.add(
            WidgetRecord(
                widget_id=widget_id,
                renderer=renderer,
                version=version,
                title=title,
                surface=surface,
                routing=routing,
                interactive=interactive,
                state=state,
            )
        )
        event = OutputEvent(
            type="widget",
            id=widget_id,
            surface=surface,
            interactive=interactive,
            payload={
                "renderer": renderer,
                "version": version,
                "title": title,
                "spec": spec,
                "state": state,
                "fallback": fallback,
                "routing": routing,
            },
        )
        return self.registry.get(widget_id), event

    async def update(
        self,
        widget_id: str,
        *,
        spec: Any = None,
        state: dict[str, Any] | None = None,
        title: str | None = None,
        fallback: str | None = None,
    ) -> None:
        """Send a patch for an open widget."""
        record = self._require(widget_id)
        patch: dict[str, Any] = {}
        if spec is not None:
            patch["spec"] = spec
        if state:
            merged = {**record.state, **state}
            if _json_size(merged) > MAX_STATE_BYTES:
                raise ValueError(f"widget state exceeds {MAX_STATE_BYTES} bytes")
            record.state = merged
            patch["state"] = dict(state)
        if title is not None:
            record.title = title
            patch["title"] = title
        if fallback is not None:
            patch["fallback"] = fallback
        if not patch:
            return
        await self._router.emit_widget(
            OutputEvent(
                type="widget",
                id=widget_id,
                update_target=widget_id,
                surface=record.surface,
                payload=patch,
            )
        )

    async def close(self, widget_id: str) -> None:
        """Close a widget and end its message streams."""
        record = self.registry.get(widget_id)
        if record is None or record.closed:
            return
        self._mark_closed(record)
        await self._emit_close(widget_id)

    @staticmethod
    def _mark_closed(record: WidgetRecord) -> None:
        record.closed = True
        for consumer in list(record.consumers):
            consumer.queue.put_nowait(None)

    async def _emit_close(self, widget_id: str) -> None:
        await self._router.emit_widget(
            OutputEvent(type="widget_close", id=widget_id, update_target=widget_id)
        )

    def _begin_close(self, record: WidgetRecord) -> asyncio.Task | None:
        """Mark ``record`` closed now and send its close from a held task."""
        if record.closed:
            return None
        self._mark_closed(record)
        return self._schedule(self._emit_close(record.widget_id))

    async def _await_close(self, closing: asyncio.Task) -> None:
        """Wait for a close up to the bound; its failure is logged, not raised."""
        try:
            await asyncio.wait_for(asyncio.shield(closing), ASK_CLOSE_BOUND_S)
        except asyncio.TimeoutError:
            logger.warning("widget close still running past its bound")
        except asyncio.CancelledError:
            raise
        except Exception:
            return

    def submit_message(self, msg: WidgetMessage) -> str:
        """Route one message; return ``accepted``, ``dropped``, ``unknown`` or ``rate_limited``.

        One that comes again under its ``message_id`` gets the answer of the first time.
        """
        if not msg.message_id:
            return self._route(msg)
        if (status := self._taken.get(msg.message_id)) is None:
            status = self._taken[msg.message_id] = self._route(msg)
            if len(self._taken) > MAX_TAKEN:
                del self._taken[next(iter(self._taken))]
        return status

    def _route(self, msg: WidgetMessage) -> str:
        if split_version_id(msg.widget_id):
            return self._legacy_message(msg)
        if self.close_abandoned(msg.widget_id):
            return "unknown"
        record = self._lookup(msg.widget_id)
        if (record is not None and record.legacy is not None) or (
            record is None and msg.widget_id in self.pending_replies
        ):
            return self._legacy_message(msg)
        if record is None or record.closed or not record.interactive:
            return "unknown"
        if not MESSAGE_NAME.fullmatch(msg.name or ""):
            return "unknown"
        if _json_size(msg.data) > MAX_MESSAGE_BYTES:
            return "dropped"
        now = _clock()
        while record.recent and now - record.recent[0] > MESSAGE_WINDOW_S:
            record.recent.popleft()
        if len(record.recent) >= MESSAGE_BURST:
            return "rate_limited"
        record.recent.append(now)

        routed_to = "drop"
        notice = page_notice(record.title, msg.name, msg.data, msg.origin)
        for consumer in record.consumers:
            if consumer.accepts(msg.name):
                consumer.queue.put_nowait(msg)
                if consumer.once:
                    record.consumers.remove(consumer)
                routed_to = "waiter"
                if notice is not None:
                    self._router.notify_activity(
                        notice.activity, notice.detail, metadata=dict(notice.metadata)
                    )
                break
        else:
            inject = getattr(self.agent, "inject_event", None)
            if record.routing == "agent" and inject is not None:
                trigger = self._trigger_for(record, msg)
                trigger.notice = notice
                self._schedule(inject(trigger))
                routed_to = "agent"
        self._schedule(
            self._router.emit_widget(
                OutputEvent(
                    type="widget_message",
                    id=msg.widget_id,
                    update_target=msg.widget_id,
                    payload={
                        "name": msg.name,
                        "data": msg.data,
                        "origin": msg.origin,
                        "routed_to": routed_to,
                    },
                )
            )
        )
        return "dropped" if routed_to == "drop" else "accepted"

    def submit_state(
        self, widget_id: str, state: dict[str, Any], *, source: Any = None
    ) -> str:
        """Merge client state, rebroadcast it to the other outputs; never wakes the agent."""
        record = self._lookup(widget_id)
        if record is None or record.closed:
            return "unknown"
        if not isinstance(state, dict):
            return "dropped"
        merged = {**record.state, **state}
        if not state_fits(merged):
            return "dropped"
        record.state = merged
        self.sending_state = self._schedule(
            self._router.emit_widget(
                OutputEvent(
                    type="widget_state",
                    id=widget_id,
                    update_target=widget_id,
                    payload={"state": dict(merged)},
                ),
                exclude=source,
            )
        )
        return "accepted"

    def find(self, widget_id: str) -> WidgetRecord | None:
        """The widget's record, restoring widgets from the session when needed."""
        return self._lookup(widget_id)

    def handle(self, widget_id: str) -> WidgetHandle | None:
        """A handle on an existing widget, or ``None`` when the id is unknown."""
        return WidgetHandle(self, widget_id) if self._lookup(widget_id) else None

    def _require(self, widget_id: str) -> WidgetRecord:
        record = self._lookup(widget_id)
        if record is None:
            raise KeyError(f"unknown widget: {widget_id}")
        return record

    def _lookup(self, widget_id: str) -> WidgetRecord | None:
        record = self.registry.get(widget_id)
        if record is None:
            self._restore_once()
            record = self.registry.get(widget_id)
        return record

    def _restore_once(self) -> None:
        """Rebuild the registry from the bound agent's session store, once per store."""
        agent = self.agent
        store = getattr(agent, "session_store", None) if agent else None
        if store is None or self._restored_from == id(store):
            return
        self._restored_from = id(store)
        try:
            events = store.get_events(agent.config.name)
        except Exception as e:
            logger.warning("widget restore failed", error=str(e), exc_info=True)
            return
        added = self.registry.restore(events)
        if added:
            logger.debug("Widgets restored", count=added)

    async def _set_awaiting(self, widget_id: str, awaiting: bool) -> None:
        """Tell renderers whether a tool call is waiting on this widget."""
        record = self.registry.get(widget_id)
        if record is None or record.closed:
            return
        if not awaiting and any(c.once for c in record.consumers):
            return
        await self._router.emit_widget(
            OutputEvent(
                type="widget",
                id=widget_id,
                update_target=widget_id,
                surface=record.surface,
                payload={"awaiting": awaiting},
            )
        )

    def _add_consumer(
        self,
        widget_id: str,
        names: set[str] | None,
        *,
        once: bool,
        of_person: bool = True,
    ) -> _Consumer:
        record = self._require(widget_id)
        consumer = _Consumer(
            names=frozenset(names) if names else None,
            queue=asyncio.Queue(),
            once=once,
            of_person=of_person,
        )
        record.consumers.append(consumer)
        return consumer

    def _remove_consumer(self, widget_id: str, consumer: _Consumer) -> None:
        record = self.registry.get(widget_id)
        if record is not None and consumer in record.consumers:
            record.consumers.remove(consumer)

    @staticmethod
    def _trigger_for(record: WidgetRecord, msg: WidgetMessage) -> TriggerEvent:
        """Build the ``widget_event`` trigger for an unclaimed message."""
        trust = ' trust="untrusted"' if msg.origin == "app" else ""
        body = _escape_markup(json.dumps(msg.data, ensure_ascii=False, default=str))
        title = _escape_markup(record.title.replace('"', "'"))
        content = (
            f'<widget_event widget="{record.widget_id}" title="{title}" '
            f'name="{msg.name}" origin="{msg.origin}"{trust}>{body}</widget_event>'
        )
        return TriggerEvent(
            type="widget_event",
            content=content,
            context={
                "widget_id": record.widget_id,
                "renderer": record.renderer,
                "name": msg.name,
                "origin": msg.origin,
                "data": msg.data,
            },
        )

    def _schedule(self, coro: Any) -> asyncio.Task:
        task = asyncio.get_running_loop().create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._task_done)
        return task

    def _task_done(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            logger.warning(
                "widget task failed",
                error=str(task.exception()),
                exc_info=task.exception(),
            )

    async def drain(self) -> None:
        """Wait for scheduled emits and injections (used by tests and shutdown)."""
        while pending := [t for t in self._tasks if not t.done()]:
            await asyncio.gather(*pending, return_exceptions=True)


__all__ = [
    "ASK_CLOSE_BOUND_S",
    "MAX_MESSAGE_BYTES",
    "MAX_STATE_BYTES",
    "MESSAGE_BURST",
    "MESSAGE_WINDOW_S",
    "RendererUnavailable",
    "WIDGET_EVENT_TYPES",
    "WidgetHandle",
    "WidgetMessage",
    "WidgetRecord",
    "WidgetRegistry",
    "WidgetService",
    "state_fits",
]
