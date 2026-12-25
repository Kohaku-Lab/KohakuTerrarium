"""The list of queued events that outputs show as waiting.

While a turn runs, or while turns are held, an event that has been queued is
shown as waiting; it moves into the conversation when a turn takes it.
"""

import asyncio
from typing import Any

from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.core.channel import quoted
from kohakuterrarium.core.event_inbox import EventEnvelope
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.given.carried import carried
from kohakuterrarium.core.pending_input import pending_id_of
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.llm.message import normalize_content_parts
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

WAITING_ACTIVITY = "event_queue"
PREVIEW_CHARS = 240
MAX_WAITING_SHOWN = 100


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


def _preview(kind: str, event: TriggerEvent, ctx: dict[str, Any]) -> str:
    if kind == "job":
        return make_job_label(event.job_id or "")[1]
    raw = ctx.get("raw_content") if kind == "channel" else None
    if kind == "trigger" and event.notice is not None:
        raw = event.notice.metadata.get("content")
    text = render_content_text(raw or event.content or event.prompt_override or "")
    if kind == "user" or len(text) <= PREVIEW_CHARS:
        return text
    return text[: PREVIEW_CHARS - 1] + "…"


def describe_waiting(env: EventEnvelope) -> dict[str, Any]:
    """Describe one queued event: id, kind, sender, channel and a preview.

    A user message keeps its whole text, so an interface can offer to edit it, and one
    with files has their names as ``files`` and its words alone as ``text``.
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
        self._event_inbox.on_change = self._schedule_waiting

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
        running = getattr(self, "_active_event_run", None) or ()
        return [env.event.content for env in (*self._event_inbox.envelopes(), *running)]

    def _queued_events(self) -> list[dict[str, Any]]:
        """Queued events no turn has taken yet; empty while nothing holds them."""
        workspace = getattr(self, "workspace", None)
        held = (
            not self._consumer_resume.is_set()
            or getattr(workspace, "move_boundary", None) is not None
        )
        if not held and getattr(self, "_active_event_run", None) is None:
            return []
        queued = [
            env
            for env in self._event_inbox.envelopes()
            if env.event.type not in (EventType.STARTUP, EventType.SHUTDOWN)
        ]
        return [describe_waiting(env) for env in queued[:MAX_WAITING_SHOWN]]

    def _schedule_waiting(self) -> None:
        """Publish once after the current step, however often the inbox changes."""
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
