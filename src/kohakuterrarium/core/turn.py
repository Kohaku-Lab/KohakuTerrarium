"""Typed turn results, streamed events, and non-destructive output capture."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from kohakuterrarium.core.spoken import SpokenText
from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.modules.output.router.turn import fails_turn

_TOOL_KINDS = ("tool_start", "tool_done", "tool_error")


@dataclass
class TextChunk:
    """A streamed piece of assistant text."""

    text: str


@dataclass
class Activity:
    """Represent non-text tool, sub-agent, status, or interaction activity."""

    kind: str
    detail: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class TurnResult:
    """Describe one complete turn, including output, activity, usage, and failure.

    ``text`` holds all that was said, a paragraph between two messages.
    ``correlation_id`` lets out-of-band callers match settlement to the event that
    initiated the turn. ``rejected`` means the event never ran, and ``stopped``
    that a plugin ended the turn; ``error`` then says why. ``error_details`` is what
    is known of a failure besides its text, ``refusal`` what a model's service refused.
    """

    status: str
    text: str = ""
    error: str | None = None
    tool_calls: list[Activity] = field(default_factory=list)
    activities: list[Activity] = field(default_factory=list)
    usage: dict[str, Any] | None = None
    duration_s: float = 0.0
    correlation_id: str | None = None
    interrupted_by_user: bool = False
    error_details: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status == "ok"


@dataclass
class TurnEnded:
    """Mark the terminal result of a streamed turn or attachment."""

    result: TurnResult


TurnEvent = TextChunk | Activity | TurnEnded


class TurnCapture(BaseOutputModule):
    """Record router output and optionally mirror it into a typed event queue.

    Capture is a secondary sink, so default outputs and other observers continue
    receiving the same events.
    """

    def __init__(self, queue: "asyncio.Queue[TurnEvent] | None" = None) -> None:
        super().__init__()
        self._said = SpokenText()
        self.activities: list[Activity] = []
        self.error: str | None = None
        self.error_details: dict[str, Any] = {}
        self.stopped = False
        self.ended = False
        self._queue = queue

    async def write(self, content: str) -> None:
        await self.write_stream(content)

    async def write_stream(self, chunk: str) -> None:
        if not chunk:
            return
        self._said.add(chunk)
        if self._queue is not None:
            self._queue.put_nowait(TextChunk(chunk))

    def on_activity(self, activity_type: str, detail: str) -> None:
        self._record(Activity(kind=activity_type, detail=detail))

    def on_activity_with_metadata(
        self, activity_type: str, detail: str, metadata: dict | None
    ) -> None:
        self._record(
            Activity(kind=activity_type, detail=detail, metadata=metadata or {})
        )

    def on_assistant_image(self, url: str, **details: Any) -> None:
        self._record(Activity(kind="assistant_image", metadata={"url": url, **details}))

    async def on_processing_start(self) -> None:
        self._record(Activity(kind="processing_start"))

    async def on_processing_end(self) -> None:
        self._record(Activity(kind="processing_end"))
        self.ended = True

    def _record(self, activity: Activity) -> None:
        self.activities.append(activity)
        self._said.note(activity.kind, activity.metadata)
        # A creature that reached one of its limits has given this answer all the same.
        ended = activity.metadata.get("creature_ended")
        fault = fails_turn(activity.kind, activity.metadata | {"stopped": False})
        if fault and self.error is None and not ended:
            self.error = activity.detail or activity.kind
            self.error_details = dict(activity.metadata)
            self.stopped = bool(activity.metadata.get("stopped"))
        if self._queue is not None:
            self._queue.put_nowait(activity)

    def end_stopped(self, reason: str) -> None:
        """Take over why a plugin ended the turn, where no activity told of it."""
        if reason and self.error is None:
            self.error, self.stopped = reason, True

    @property
    def text(self) -> str:
        return self._said.text

    @property
    def reply(self) -> str:
        """What was said since something else joined the turn."""
        return self._said.reply

    def build_result(self, status: str, *, duration_s: float = 0.0) -> TurnResult:
        """Assemble the :class:`TurnResult` for the captured turn."""
        if status == "ok" and self.error is not None:
            status = "stopped" if self.stopped else "error"
        usage: dict[str, Any] | None = None
        for activity in reversed(self.activities):
            meta = activity.metadata
            if meta and ("total_tokens" in meta or "usage" in meta):
                usage = meta.get("usage") or meta
                break
        return TurnResult(
            status=status,
            text=self.text,
            error=self.error,
            tool_calls=[a for a in self.activities if a.kind in _TOOL_KINDS],
            activities=list(self.activities),
            usage=usage,
            duration_s=duration_s,
            error_details=self.error_details,
        )


class FollowUpCapture(TurnCapture):
    """Record the turns that follow a driven turn, one reply per turn.

    Attach it before the driven turn: it records nothing until ``driven``, the
    capture of that turn, has ended, and keeps nothing of a turn for which
    ``is_of_others`` was true in the end.
    """

    def __init__(
        self, driven: TurnCapture, is_of_others: Callable[[], bool] | None = None
    ) -> None:
        super().__init__()
        self.driven = driven
        self.turns = 0
        self._is_of_others = is_of_others
        self._in_turn = False
        self._leaves_out = False
        self._turns_said: list[SpokenText] = []
        # What was recorded before the running turn.
        self._before: dict[str, Any] = {}

    @property
    def replies(self) -> list[str]:
        return [said.reply for said in self._turns_said]

    async def on_processing_start(self) -> None:
        if self.driven.ended:
            self._drop_of_others()
            self.turns += 1
            self._in_turn = True
            self._turns_said.append(SpokenText())
            self._before = {
                "activities": list(self.activities),
                "error": self.error,
                "error_details": self.error_details,
                "stopped": self.stopped,
            }
        await super().on_processing_start()

    async def on_processing_end(self) -> None:
        await super().on_processing_end()
        self._drop_of_others()

    async def write_stream(self, chunk: str) -> None:
        if not self._takes():
            return
        if self._turns_said:
            self._turns_said[-1].add(chunk)
        await super().write_stream(chunk)

    def _record(self, activity: Activity) -> None:
        if self._takes():
            if self._turns_said:
                self._turns_said[-1].note(activity.kind, activity.metadata)
            super()._record(activity)

    def _takes(self) -> bool:
        """Whether to record what comes; a message can join a turn at any time."""
        if self._in_turn:
            self._leaves_out = self._is_of_others is not None and self._is_of_others()
            return True
        return self.driven.ended and not self._leaves_out

    def _drop_of_others(self) -> None:
        """End the record of a turn, without it when it was of others."""
        if self._in_turn and self._leaves_out:
            self._turns_said[-1] = SpokenText()
            vars(self).update(self._before)
        self._in_turn = False

    def fold_into(self, first: TurnResult, failure: str | None) -> TurnResult:
        """``first`` extended by the recorded turns; ``failure`` = a timeout.

        The text is the last reply, whether what it answers joined a turn or began one.
        """
        self._drop_of_others()
        later = self.build_result("timeout" if failure else "ok")
        begun = self.driven.reply or first.text
        said = [text for text in (begun, *self.replies) if text.strip()]
        return replace(
            first,
            status=later.status,
            text=said[-1] if said else "",
            error=failure or later.error,
            error_details=later.error_details,
            tool_calls=first.tool_calls + later.tool_calls,
            activities=first.activities + later.activities,
            usage=later.usage or first.usage,
        )


class ReplyCapture(BaseOutputModule):
    """Collect the text of the turn(s) that answer one request.

    The chunks joined are the whole text, with a paragraph between two messages.
    A capture stays open while a turn is attached or its event still waits
    in the inbox.
    """

    def __init__(self) -> None:
        super().__init__()
        self.chunks: "asyncio.Queue[str | None]" = asyncio.Queue()
        self.joined = False
        self._said = SpokenText()
        self._turns = 0
        self._queued = False
        self._closed = False

    async def write(self, content: str) -> None:
        if not self._closed and (piece := self._said.add(content)):
            self.chunks.put_nowait(piece)

    def on_activity(self, activity_type: str, detail: str) -> None:
        self._said.note(activity_type)

    def on_activity_with_metadata(
        self, activity_type: str, detail: str, metadata: dict | None
    ) -> None:
        self._said.note(activity_type, metadata)

    async def on_processing_start(self) -> None:
        self._said.part()

    @property
    def closed(self) -> bool:
        return self._closed

    def mark_queued(self, queued: bool = True) -> None:
        """Track whether the request's envelope still waits in the inbox."""
        self.joined = True
        self._queued = queued
        self._maybe_close()

    def attach_turn(self) -> None:
        """Attach this capture to a running turn."""
        self._turns += 1

    def detach_turn(self) -> None:
        """Detach from a finished turn; close once nothing else is owed."""
        self._turns = max(0, self._turns - 1)
        self._maybe_close()

    def close(self) -> None:
        """End the stream once, sending the terminal sentinel."""
        if not self._closed:
            self._closed = True
            self.chunks.put_nowait(None)

    def _maybe_close(self) -> None:
        if not self._closed and self._turns == 0 and not self._queued:
            self.close()


class _ObserverCapture(TurnCapture):
    """The capture of an observer; the agent stopping ends its queue."""

    async def _on_stop(self) -> None:
        self._queue.put_nowait(None)


class AgentEventStream:
    """Observe an agent's typed output until it is detached or the agent stops.

    Each attachment is an independent secondary sink, allowing concurrent
    non-destructive observers.
    """

    def __init__(self, agent: Any) -> None:
        self._agent = agent
        self._queue: "asyncio.Queue[TurnEvent | None]" = asyncio.Queue()
        self._capture = _ObserverCapture(queue=self._queue)
        self._open = False
        self._ended = False

    async def __aenter__(self) -> "AgentEventStream":
        self._agent.output_router.add_secondary(self._capture)
        self._open = True
        return self

    async def __aexit__(self, *exc: Any) -> None:
        self.close()

    def close(self) -> None:
        """Detach from the router; the iterator then stops."""
        if self._open:
            self._agent.output_router.remove_secondary(self._capture)
            self._open = False
            self._queue.put_nowait(None)

    def __aiter__(self) -> "AgentEventStream":
        return self

    async def __anext__(self) -> TurnEvent:
        event = None
        if not self._ended:
            event = await self._queue.get()
        if event is None:
            self._ended = True
            raise StopAsyncIteration
        return event
