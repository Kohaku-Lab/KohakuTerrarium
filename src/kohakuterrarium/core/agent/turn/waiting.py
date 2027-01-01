"""The list of queued events that outputs show as waiting.

While a turn runs, or while turns are held, an event that has been queued is
shown as waiting; it moves into the conversation when a turn takes it.
"""

import asyncio
from typing import Any

import kohakuterrarium.session.store.records.channel_activity as channel_activity
from kohakuterrarium.core.agent.turn.later import LATER, is_later
from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.core.channel import quoted
from kohakuterrarium.core.controller.context import format_events_for_context
from kohakuterrarium.core.incoming.inbox import EventEnvelope
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.given.carried import carried
from kohakuterrarium.core.incoming.pending import pending_id_of, stamp_pending_id
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.llm.message import normalize_content_parts
from kohakuterrarium.session.history.inbound import (
    CALL_CUT,
    CALL_LOST,
    CRASHED,
    MORE_ALLOWED,
    RESTARTED,
    SERVICE_BACK,
    THOUGHT_CUT,
)
from kohakuterrarium.session.history.speaker import USER_NAMES
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

WAITING_ACTIVITY = "event_queue"
PREVIEW_CHARS = 240
# What came can be read whole while it waits.
_WHOLE_KINDS = frozenset({"user", "message", "wire", "channel", "trigger"})
MAX_WAITING_SHOWN = 100
# What a creature is told by itself when it goes on; it is made anew each time.
_GO_ON = frozenset(
    {RESTARTED, CRASHED, SERVICE_BACK, MORE_ALLOWED, CALL_CUT, CALL_LOST, THOUGHT_CUT}
)


def _kind(event: TriggerEvent) -> str:
    """Name the kind of a waiting event for the interfaces."""
    if event.type == EventType.USER_INPUT:
        return "user"
    if event.type == EventType.TOOL_COMPLETE:
        return "job"
    if event.type == EventType.CHANNEL_MESSAGE:
        return "channel"
    if event.type == EventType.CREATURE_OUTPUT:
        origin = str((event.context or {}).get("source_event_type") or "")
        return "message" if origin.startswith("group_") else "wire"
    return "drive" if event.type.startswith("drive_") else "trigger"


def is_from_teammate(event: TriggerEvent) -> bool:
    """Whether another creature said ``event``, to this one or in a channel."""
    if _kind(event) == "channel":
        return (event.context or {}).get("sender") not in USER_NAMES
    return event.type == EventType.CREATURE_OUTPUT


def is_mail(event: TriggerEvent) -> bool:
    """Whether nobody would send ``event`` again if it were lost in the queue."""
    if event.type in (EventType.STARTUP, EventType.SHUTDOWN):
        return False
    made_anew = _kind(event) in ("user", "job", "drive")
    return not made_anew and (event.context or {}).get("trigger") not in _GO_ON


def _kept_mail(mail_id: str, event: TriggerEvent) -> dict[str, Any]:
    """What the session file holds of an unread event."""
    text = render_content_text(format_events_for_context([event]))
    if not is_later(event):
        return {"id": mail_id, "text": text}
    context = event.context
    return {
        "id": mail_id,
        "text": text,
        LATER: context[LATER],
        "channel": context.get("channel") or "",
        "message_id": context.get("message_id") or "",
        "sender": context.get("sender") or "",
    }


def _preview(kind: str, event: TriggerEvent, ctx: dict[str, Any]) -> str:
    if kind == "job":
        return make_job_label(event.job_id or "")[1]
    raw = ctx.get("raw_content") if kind == "channel" else None
    if kind == "trigger" and event.notice is not None:
        raw = event.notice.metadata.get("content")
    text = render_content_text(raw or event.content or event.prompt_override or "")
    if kind in _WHOLE_KINDS or len(text) <= PREVIEW_CHARS:
        return text
    return text[: PREVIEW_CHARS - 1] + "…"


def _in_channel(event: TriggerEvent, kind: str, aside: bool) -> dict[str, Any]:
    if kind != "channel":
        return {}
    message_id = str(event.context.get("message_id") or "")
    return {"message_id": message_id, LATER: aside or is_later(event)}


def describe_waiting(env: EventEnvelope, aside: bool = False) -> dict[str, Any]:
    """Describe one queued event: id, kind, sender, channel and a preview.

    What came keeps its whole text; that of the user can be offered for editing, and one
    with files has their names as ``files`` and its words alone as ``text``. A channel
    message has its ``message_id``, and ``later`` when it opens no turn by itself, as one
    that is ``aside``.
    """
    event = env.event
    ctx = event.context or {}
    kind = _kind(event)
    pending_id = pending_id_of(event)
    sender = ""
    if kind in ("message", "wire", "channel"):
        sender = ctx.get("source_name") or ctx.get("source") or ctx.get("sender") or ""
    elif kind == "trigger" and event.notice is not None:
        told = event.notice.metadata
        sender = told.get("trigger_id") or told.get("page") or ""
    return {
        "id": str(pending_id or f"event_{env.number}"),
        "kind": kind,
        "from": str(sender),
        "channel": str(ctx.get("channel") or ""),
        "preview": _preview(kind, event, ctx),
        "editable": kind == "user"
        and bool(pending_id)
        and isinstance(event.content, str),
        **(carried(event.content) if kind == "user" else {}),
        **_in_channel(event, kind, aside),
        **quoted(ctx),
    }


def describe_unsent(entry: dict[str, Any]) -> dict[str, Any]:
    """Describe an input that the user has yet to send or take back."""
    content = entry["content"]
    if isinstance(content, list):
        content = normalize_content_parts(content) or ""
    return {
        "id": entry["id"],
        "kind": "user",
        "from": "",
        "channel": "",
        "preview": render_content_text(content),
        "editable": False,
        "unsent": True,
        **carried(content),
    }


class AgentWaitingMixin:
    """Publish what waits in the inbox whenever that changes."""

    def _init_waiting_state(self) -> None:
        self._waiting_shown: list[dict[str, Any]] = []
        self._unsent: dict[str, dict[str, Any]] = {}
        self._waiting_scheduled = False
        # What the session file holds as unread: its id, and the channel in which it is
        # read later.
        self._mail_kept: dict[str, str | None] = {}
        self._event_inbox.on_change = self.queue_changed
        self.reads_later.on_activity = self._keep_activity

    def _keep_activity(self) -> None:
        if self._session_output is not None:
            self._session_output.keep_channel_activity(self.reads_later.activity())

    def follow_session(self) -> None:
        """Go on with what the session attached last knows, and have it hold what waits."""
        if not self.reads_later.wrote:
            saved = channel_activity.read(self.session_store, self.config.name)
            self.reads_later.recall(saved)
        else:
            self._keep_activity()
        self._follow_limit()
        self._mail_kept = {}
        self._keep_mail()

    def hold_unsent(self, entry: dict[str, Any]) -> None:
        """Show the input ``{id, content}`` as not sent until the user decides."""
        self._unsent[entry["id"]] = entry
        self._schedule_waiting()

    def take_unsent(self, input_id: str) -> dict[str, Any] | None:
        """Give an input of :meth:`hold_unsent` up; ``None`` when it is not there."""
        entry = self._unsent.pop(input_id, None)
        if entry is not None:
            self._schedule_waiting()
        return entry

    def pending_content(self, pending_id: str) -> Any:
        """What an input that waits or is not sent says; ``None`` when there is none."""
        if pending_id in self._unsent:
            return self._unsent[pending_id]["content"]
        queued = (env.event for env in self._event_inbox.envelopes())
        return next(
            (event.content for event in queued if pending_id_of(event) == pending_id),
            None,
        )

    @property
    def waiting_events(self) -> list[dict[str, Any]]:
        """What is not sent, and the queued events that wait for a turn."""
        return [*map(describe_unsent, self._unsent.values()), *self._queued_events()]

    @property
    def unrecorded_contents(self) -> list[Any]:
        """What the events hold that wait or belong to the running turn."""
        running = self.running_turn.run if self.running_turn is not None else ()
        return [env.event.content for env in (*self._event_inbox.envelopes(), *running)]

    def _held_events(self) -> list[EventEnvelope]:
        """Queued events no turn has taken yet; while nothing holds them, what is set aside."""
        held = self.loop.is_held or self._move_boundary() is not None
        if not held and self.running_turn is None:
            return list(self._event_inbox.aside)
        return [
            env
            for env in self._event_inbox.envelopes()
            if env.event.type not in (EventType.STARTUP, EventType.SHUTDOWN)
        ]

    def _queued_events(self) -> list[dict[str, Any]]:
        aside = {id(env) for env in self._event_inbox.aside}
        return [
            describe_waiting(env, id(env) in aside)
            for env in self._held_events()[:MAX_WAITING_SHOWN]
        ]

    def _keep_mail(self) -> None:
        """Have the session file hold what others sent and no turn has recorded."""
        if self._session_output is None:
            return
        running = self.running_turn.run if self.running_turn is not None else ()
        mail = {
            stamp_pending_id(env.event): env.event
            for env in (*running, *self._event_inbox.envelopes())
            if is_mail(env.event)
        }
        kept = {
            mail_id: event.context.get("channel") if is_later(event) else None
            for mail_id, event in mail.items()
        }
        if kept == self._mail_kept:
            return
        self._mail_kept = kept
        self._session_output.keep_mail(
            [_kept_mail(mail_id, event) for mail_id, event in mail.items()]
        )

    def _schedule_waiting(self) -> None:
        """Publish what waits, and whether the creature works, once after the current
        step, however often that changes."""
        if self._waiting_scheduled:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._waiting_scheduled = True
        loop.call_soon(self._publish_waiting)

    def _publish_waiting(self) -> None:
        self._waiting_scheduled = False
        self._tell_work()
        self._keep_mail()
        waiting = self.waiting_events
        if waiting == self._waiting_shown:
            return
        self._waiting_shown = waiting
        try:
            self.output_router.notify_activity(
                WAITING_ACTIVITY, "", metadata={"waiting": waiting}
            )
        except Exception as exc:
            logger.warning(
                "Waiting events were not shown", error=str(exc), exc_info=True
            )
