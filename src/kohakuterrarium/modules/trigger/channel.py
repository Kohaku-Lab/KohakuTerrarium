"""Channel trigger - fires when a message arrives on a named channel."""

import asyncio
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime
from typing import Any

from kohakuterrarium.core.channel import (
    UNREAD,
    AgentChannel,
    ChannelMessage,
    ChannelRegistry,
    ChannelSubscription,
    short_id,
)
from kohakuterrarium.core.events import LATER, EventType, TriggerEvent
from kohakuterrarium.core.session import get_channel_registry
from kohakuterrarium.llm.message import TextPart, normalize_content_parts
from kohakuterrarium.modules.trigger.base import BaseTrigger
from kohakuterrarium.modules.trigger.channel_text import read_now_too
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class ChannelTrigger(BaseTrigger):
    """Fire when a named queue or broadcast channel receives a message."""

    resumable = True
    universal = True

    setup_tool_name = "watch_channel"
    setup_description = (
        "Wake yourself when a message arrives on a named channel. Use it outside a "
        "group. Not for a channel of your group - use group_channel."
    )
    setup_param_schema = {
        "type": "object",
        "properties": {
            "channel_name": {
                "type": "string",
                "description": "Channel name to listen on (creature or shared).",
            },
            "prompt": {
                "type": "string",
                "description": (
                    "Prompt injected when a message arrives. Supports "
                    "{content}, {channel}, {sender}, {message_id}, {short_id}, and "
                    "message metadata placeholders."
                ),
            },
            "filter_sender": {
                "type": "string",
                "description": "Only fire when sender matches (whitelist).",
            },
        },
        "required": ["channel_name"],
    }
    setup_full_doc = (
        "You are woken whenever a message is delivered to `channel_name`. `prompt` "
        "may hold `{content}`, `{channel}`, `{sender}`, `{message_id}`, `{short_id}` "
        "and names of the message's metadata. `filter_sender` limits it to one "
        "sender. Your own messages do not wake you. `delete_trigger` ends it."
    )

    @classmethod
    def post_setup(cls, trigger: "ChannelTrigger", context: Any) -> None:
        """Wire registry + self-ignore from the invoking agent's context."""
        agent = getattr(context, "agent", None) if context else None
        if getattr(trigger, "_registry", None) is None and agent is not None:
            env = getattr(agent, "environment", None)
            if env is not None and getattr(env, "shared_channels", None) is not None:
                trigger._registry = env.shared_channels
            else:
                session = getattr(agent, "session", None)
                if (
                    session is not None
                    and getattr(session, "channels", None) is not None
                ):
                    trigger._registry = session.channels
        if not trigger.ignore_sender:
            agent_name = getattr(context, "agent_name", None)
            if agent_name:
                trigger.ignore_sender = agent_name
        if not trigger.ignore_sender_id and agent is not None:
            creature_id = getattr(agent, "_creature_id", None) or getattr(
                agent, "creature_id", None
            )
            if creature_id:
                trigger.ignore_sender_id = creature_id

    def __init__(
        self,
        channel_name: str,
        subscriber_id: str | None = None,
        prompt: str | None = None,
        filter_sender: str | None = None,
        ignore_sender: str | None = None,
        ignore_sender_id: str | None = None,
        registry: ChannelRegistry | None = None,
        session: Any | None = None,
        **options: Any,
    ):
        """Initialize channel selection, filtering, and registry resolution."""
        super().__init__(prompt=prompt, **options)
        self.channel_name = channel_name
        self.subscriber_id = subscriber_id
        self.filter_sender = filter_sender
        self.ignore_sender = ignore_sender
        self.ignore_sender_id = ignore_sender_id
        self._registry = registry
        self._session = session
        self._subscription: ChannelSubscription | None = None
        # Takes what is there, set by the manager that runs the trigger.
        self.on_arrival: Callable[["ChannelTrigger"], None] | None = None
        # Gives a line to add to the first message that is read.
        self.first_note: Callable[[], str] | None = None
        # Says whether a message waits and opens no turn by itself.
        self.reads_later: Callable[[ChannelMessage], bool | str] | None = None
        # Names the others who read a message now too.
        self.read_with: Callable[[ChannelMessage], list[str]] | None = None
        # Gives a line on how an answer to a message gets into the channel.
        self.hint: Callable[[ChannelMessage], str] | None = None

    async def _on_start(self) -> None:
        """Resolve registry on start."""
        if self._registry is None:
            if self._session is not None:
                self._registry = self._session.channels
            else:
                self._registry = get_channel_registry()
        self.subscribe()
        logger.debug("Channel trigger started", channel=self.channel_name)

    def to_resume_dict(self) -> dict[str, Any]:
        """Serialize for session persistence."""
        return {
            "channel_name": self.channel_name,
            "subscriber_id": self.subscriber_id,
            "prompt": self.prompt,
            "filter_sender": self.filter_sender,
            "ignore_sender": self.ignore_sender,
            "ignore_sender_id": self.ignore_sender_id,
        }

    @classmethod
    def from_resume_dict(cls, data: dict[str, Any]) -> "ChannelTrigger":
        """Re-create from saved config. Registry/session set later by caller."""
        return cls(
            channel_name=data["channel_name"],
            subscriber_id=data.get("subscriber_id"),
            prompt=data.get("prompt"),
            filter_sender=data.get("filter_sender"),
            ignore_sender=data.get("ignore_sender"),
            ignore_sender_id=data.get("ignore_sender_id"),
        )

    def subscribe(self) -> None:
        """Receive every message that is sent on the broadcast channel from now on."""
        if self._subscription is not None or self._registry is None:
            return
        channel = self._registry.get(self.channel_name)
        if isinstance(channel, AgentChannel):
            self._subscription = channel.subscribe(
                self.subscriber_id or f"trigger_{self.channel_name}_{id(self):x}",
                self._arrived,
            )

    def _arrived(self) -> None:
        if self.on_arrival is not None:
            self.on_arrival(self)

    def release(self) -> list[TriggerEvent]:
        """Stop listening and return what was received but not read yet."""
        unread = self.drain_ready() if self._subscription is not None else []
        self._running = False
        self._unsubscribe()
        return unread

    def _unsubscribe(self) -> None:
        if self._subscription is not None:
            self._subscription.unsubscribe()
            self._subscription = None

    async def _on_stop(self) -> None:
        """Clean up subscription and log stop."""
        self._unsubscribe()
        logger.debug("Channel trigger stopped", channel=self.channel_name)

    async def wait_for_trigger(self) -> TriggerEvent | None:
        """Wait for a message on the channel."""
        if not self._running:
            return None

        channel = self._registry.get_or_create(self.channel_name)

        while self._running:
            if isinstance(channel, AgentChannel):
                self.subscribe()
                msg = await self._subscription.receive()
            else:
                try:
                    # Bounded, so that a stop ends an otherwise idle wait.
                    msg = await channel.receive(timeout=1.0)
                except asyncio.TimeoutError:
                    continue
            if msg is None or self._should_skip(msg):
                continue
            return self._message_to_event(msg)

        return None

    def drain_ready(self) -> list[TriggerEvent]:
        """Drain queued messages while applying the normal sender filters."""
        source: Any = self._subscription
        if source is None:
            if not self._running or self._registry is None:
                return []
            source = self._registry.get_or_create(self.channel_name)
            if isinstance(source, AgentChannel):
                return []
        events: list[TriggerEvent] = []
        while True:
            msg = source.try_receive()
            if msg is None:
                break
            if self._should_skip(msg):
                continue
            events.append(self._message_to_event(msg))
        return events

    def recorded_event(self, row: dict[str, Any]) -> TriggerEvent:
        """The event of a message as the session recorded it."""
        return self._message_to_event(
            ChannelMessage(
                sender=row.get("sender") or "",
                content=row.get("content") or "",
                metadata=dict(row.get("metadata") or {}),
                timestamp=datetime.fromtimestamp(row.get("ts") or 0),
                message_id=row.get("message_id") or "",
                reply_to=row.get("reply_to"),
                channel=self.channel_name,
                sender_id=row.get("sender_id"),
                quote=row.get("quote"),
                attention=row.get("attention"),
            ),
            is_new=False,
        )

    def _should_skip(self, msg: Any) -> bool:
        """Return whether sender filters exclude a delivered message."""
        if self.filter_sender and msg.sender != self.filter_sender:
            return True
        sender_id = getattr(msg, "sender_id", None)
        own_ids = {self.ignore_sender_id, self.host_creature_id} - {None, ""}
        if sender_id and own_ids:
            return sender_id in own_ids
        if self.ignore_sender and msg.sender == self.ignore_sender:
            return True
        return False

    def _message_to_event(self, msg: Any, *, is_new: bool = True) -> TriggerEvent:
        """Build an event whose prompt carries the text and whose content keeps media parts."""
        media: list[Any] = []
        if isinstance(msg.content, list):
            parts = normalize_content_parts(msg.content) or []
            media = [part for part in parts if not isinstance(part, TextPart)]
            content = "\n".join(
                part.text for part in parts if isinstance(part, TextPart) and part.text
            )
        else:
            content = msg.content if isinstance(msg.content, str) else str(msg.content)
        answered = self._answered(msg)
        if answered:
            content = f"{answered}\n{content}" if content else answered
        later = self.reads_later(msg) if self.reads_later is not None else False
        note = self.first_note() if self.first_note is not None else ""
        self.first_note = None
        if is_new and not later and self.read_with is not None:
            note = "\n".join(filter(None, [read_now_too(self.read_with(msg)), note]))
        if not later and self.hint is not None:
            note = "\n".join(filter(None, [note, self.hint(msg)]))
        if note:
            content = f"{content}\n{note}" if content else note
        event_prompt = self._render_prompt(msg, content)
        if media and event_prompt is None:
            media = [TextPart(text=content), *media] if content else media
        event = self._create_event(
            EventType.CHANNEL_MESSAGE,
            content=media or event_prompt or content,
            context={
                "sender": msg.sender,
                "channel": self.channel_name,
                "message_id": msg.message_id,
                "sent_at": msg.timestamp.timestamp(),
                "raw_content": msg.content,
                "reply_to": msg.reply_to or "",
                "quote": msg.quote,
                "answered": answered,
                "note": note,
                **msg.metadata,
                "sender_id": msg.sender_id,
                UNREAD: (msg.attention or {}).get(UNREAD) or [],
                LATER: later,
            },
        )
        if event_prompt is not None:
            event.prompt_override = event_prompt
        return event

    def _answered(self, msg: Any) -> str:
        """One line that says which message this one answers, or ""."""
        quote = msg.quote
        if not quote:
            return ""
        whose = f"{quote['sender']}'s"
        writer_id = quote.get("sender_id")
        if writer_id and writer_id in (self.ignore_sender_id, self.host_creature_id):
            whose = "your"
        elif msg.sender == quote["sender"] and msg.sender_id == writer_id:
            whose = "their own"
        return f'(in reply to {whose} message: "{quote["text"]}")'

    def _render_prompt(self, msg: Any, content: str) -> str | None:
        """Render the prompt template against channel message metadata."""
        if not self.prompt:
            return None
        values = defaultdict(str, msg.metadata)
        values.update(
            {
                "content": content,
                "sender": msg.sender,
                "channel": self.channel_name,
                "message_id": msg.message_id,
                "short_id": short_id(msg.message_id),
                "reply_to": msg.reply_to or "",
                "sender_id": getattr(msg, "sender_id", None) or "",
            }
        )
        return self.prompt.format_map(values)
