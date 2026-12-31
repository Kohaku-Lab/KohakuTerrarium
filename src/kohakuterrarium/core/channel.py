"""
Named async channel system for cross-component communication.

Provides queue-based and broadcast channel types for decoupled communication
between agents, tools, and other framework components.

Channel types:
- SubAgentChannel (queue): Point-to-point, one consumer receives each message
- AgentChannel (broadcast): All subscribers receive every message
"""

import asyncio
import re
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from concurrent.futures import Future
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import uuid4

from kohakuterrarium.llm.message import FilePart, ImagePart, normalize_content_parts
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def generate_message_id() -> str:
    """Generate a unique message ID."""
    return f"msg_{uuid4().hex[:12]}"


SHORT_ID_CHARS = 6
"""How much of a message id a creature is shown."""

QUOTE_CHARS = 120

# In ``ChannelMessage.attention``: whose messages its sender had still to read.
UNREAD = "unread"
"""How much of an answered message goes along with its answer."""

_UI_BLOCK = re.compile(r"<ui\b.*?(?:</ui>|\Z)", re.DOTALL | re.IGNORECASE)


def short_id(message_id: str) -> str:
    """The form of a message id that creatures read and answer with."""
    if not message_id.startswith("msg_"):
        return message_id
    return message_id.removeprefix("msg_")[:SHORT_ID_CHARS]


def is_message(message_id: Any, wanted: str) -> bool:
    """Whether ``wanted`` is this message id, whole or in its short form."""
    if not isinstance(message_id, str) or not message_id:
        return False
    return wanted in (message_id, short_id(message_id))


def plain_text(content: Any) -> str:
    """The text of a message, with pictures and files by name.

    What is neither text nor a list of parts is told as Python prints it.
    """
    if not isinstance(content, str | list | None):
        return str(content)
    parts = normalize_content_parts(content)
    if parts is None or isinstance(parts, str):
        return parts or ""
    words = []
    for part in parts:
        if isinstance(part, ImagePart):
            words.append(
                f"[image {part.source_name}]" if part.source_name else "[image]"
            )
        elif isinstance(part, FilePart):
            words.append(f"[file {part.name or part.path or ''}]".replace(" ]", "]"))
        else:
            words.append(getattr(part, "text", "") or "")
    return " ".join(words)


def quote_of(message: Any) -> dict[str, Any]:
    """Who wrote a message and how it begins, as carried by an answer to it.

    ``message`` is a ``ChannelMessage`` or its recorded row.
    """

    def read(name: str) -> Any:
        if isinstance(message, dict):
            return message.get(name)
        return getattr(message, name, None)

    text = " ".join(_UI_BLOCK.sub("[inline UI]", plain_text(read("content"))).split())
    if len(text) > QUOTE_CHARS:
        text = text[:QUOTE_CHARS].rstrip() + "…"
    return {
        "sender": read("sender") or "",
        "sender_id": read("sender_id"),
        "text": text,
    }


def quoted(message: dict[str, Any]) -> dict[str, Any]:
    """What a view of ``message`` shows of the one it answers: ``reply_to`` and ``quote``;
    empty when it answers none."""
    if not message.get("quote"):
        return {}
    return {"reply_to": message.get("reply_to") or "", "quote": message["quote"]}


@dataclass
class ChannelMessage:
    """A channel message with display and stable routing identities.

    ``sender_id`` distinguishes creatures that share a display ``sender``;
    consumers fall back to ``sender`` for messages from older producers.
    ``quote`` describes the message ``reply_to`` names (see ``quote_of``).
    ``attention`` says who reads it at once: ``named``, the ids of those it is for, and
    ``now``, further ones; ``"*"`` is everybody. Without it all do. ``open``: who receives
    it on another machine is to see whom it names. ``unread``: the ids of those whose
    messages in the channel its sender had still to read. ``model``: which model wrote it,
    ``provider/name[@variations]``, when that is known.
    """

    sender: str
    content: str | dict | list[dict]
    metadata: dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)
    message_id: str = field(default_factory=generate_message_id)
    reply_to: str | None = None
    channel: str | None = None
    sender_id: str | None = None
    quote: dict[str, Any] | None = None
    attention: dict[str, Any] | None = None
    model: str | None = None

    def fields(self) -> dict[str, Any]:
        """The JSON fields that every view of a message shares, without its time."""
        return {
            "message_id": self.message_id,
            "sender": self.sender,
            "sender_id": self.sender_id,
            "content": self.content,
            "reply_to": self.reply_to,
            "quote": self.quote,
            "attention": self.attention,
            "model": self.model,
        }


class BaseChannel(ABC):
    """Base interface for all channel types."""

    def __init__(self, name: str, description: str = "", max_history: int = 200):
        self.name = name
        self.description = description
        self.history: list[ChannelMessage] = []
        self._max_history = max_history
        self._on_send_callbacks: list[Any] = []
        # Finds a recorded message that is no longer in ``history``.
        self.find_recorded: Callable[[str], Awaitable[Any]] | None = None
        # Completes a message before anybody gets it.
        self.before_send: Callable[[ChannelMessage], None] | None = None

    async def _attach_quote(self, message: ChannelMessage) -> None:
        """Give an answer the whole id and the quote of the message it answers.

        Of several messages with the same short id the newest is meant.
        """
        wanted = (message.reply_to or "").removeprefix("#")
        if not wanted or message.quote is not None:
            return
        found = next(
            (m for m in reversed(self.history) if is_message(m.message_id, wanted)),
            None,
        )
        if found is None and self.find_recorded is not None:
            try:
                found = await self.find_recorded(wanted)
            except Exception as e:
                logger.warning("quote lookup failed", error=str(e), exc_info=True)
        if found is None:
            return
        message.quote = quote_of(found)
        message.reply_to = (
            found.get("message_id") if isinstance(found, dict) else found.message_id
        ) or wanted

    def on_send(self, callback: Any) -> None:
        """Register a callback fired on every send (before queue consumption).

        Callback signature: callback(channel_name: str, message: ChannelMessage)
        Works for both queue and broadcast channels. A broadcast is sent once the
        ``concurrent.futures.Future`` that a callback returns is done.
        """
        self._on_send_callbacks.append(callback)

    def remove_on_send(self, callback: Any) -> None:
        """Remove a send callback."""
        self._on_send_callbacks = [
            cb for cb in self._on_send_callbacks if cb is not callback
        ]

    def _fire_on_send(self, message: ChannelMessage) -> list[Future]:
        """Fire all send callbacks; the writes that they began."""
        begun = []
        for cb in self._on_send_callbacks:
            try:
                write = cb(self.name, message)
            except Exception as e:
                logger.warning("on_send callback error", error=str(e), exc_info=True)
                continue
            if isinstance(write, Future):
                begun.append(write)
        return begun

    @abstractmethod
    async def send(self, message: ChannelMessage) -> None: ...

    @property
    @abstractmethod
    def channel_type(self) -> str: ...

    @property
    @abstractmethod
    def empty(self) -> bool: ...

    @property
    @abstractmethod
    def qsize(self) -> int: ...


class SubAgentChannel(BaseChannel):
    """Named async queue channel for point-to-point communication.

    Each message is consumed by exactly one receiver. Suitable for
    sub-agent communication where one consumer processes each message.
    """

    def __init__(self, name: str, maxsize: int = 0, description: str = ""):
        super().__init__(name, description=description)
        self._queue: asyncio.Queue[ChannelMessage] = asyncio.Queue(maxsize=maxsize)

    @property
    def channel_type(self) -> str:
        return "queue"

    async def send(self, message: ChannelMessage) -> None:
        """Send a message to the channel.

        Emits a ``channel_backpressure`` callback (via
        :meth:`on_send` subscribers) if the bounded queue is full at
        call time — tells the session store the producer blocked.
        """
        message.channel = self.name
        await self._attach_quote(message)
        self.history.append(message)
        if len(self.history) > self._max_history:
            self.history = self.history[-self._max_history :]
        self._fire_on_send(message)
        # Bounded queue back-pressure — observability only.
        if self._queue.maxsize and self._queue.full():
            wait_start = asyncio.get_event_loop().time()
            await self._queue.put(message)
            wait_ms = (asyncio.get_event_loop().time() - wait_start) * 1000.0
            logger.info(
                "channel_backpressure",
                channel=self.name,
                wait_ms=round(wait_ms, 2),
                sender=message.sender,
            )
        else:
            await self._queue.put(message)
        logger.debug(
            "Message sent on channel '%s' from '%s'",
            self.name,
            message.sender,
        )

    async def receive(self, timeout: float | None = None) -> ChannelMessage:
        """Receive a message from the channel. Blocks until available.

        Args:
            timeout: Maximum seconds to wait. None means wait indefinitely.

        Returns:
            The next ChannelMessage from the channel.

        Raises:
            asyncio.TimeoutError: If timeout is exceeded before a message arrives.
        """
        if timeout is not None:
            message = await asyncio.wait_for(self._queue.get(), timeout=timeout)
        else:
            message = await self._queue.get()
        logger.debug(
            "Message received on channel '%s' from '%s'",
            self.name,
            message.sender,
        )
        return message

    def try_receive(self) -> ChannelMessage | None:
        """Non-blocking receive. Returns None if the channel is empty."""
        try:
            message = self._queue.get_nowait()
            logger.debug(
                "Message received (non-blocking) on channel '%s' from '%s'",
                self.name,
                message.sender,
            )
            return message
        except asyncio.QueueEmpty:
            return None

    @property
    def empty(self) -> bool:
        """Whether the channel has no pending messages."""
        return self._queue.empty()

    @property
    def qsize(self) -> int:
        """Approximate number of messages in the channel."""
        return self._queue.qsize()


class ChannelSubscription:
    """A subscriber's view of a broadcast channel."""

    def __init__(
        self,
        channel: "AgentChannel",
        subscriber_id: str,
        queue: asyncio.Queue[ChannelMessage | None],
    ):
        self._channel = channel
        self.subscriber_id = subscriber_id
        self._queue = queue

    async def receive(self, timeout: float | None = None) -> ChannelMessage | None:
        """Receive the next message. Blocks until available.

        Args:
            timeout: Maximum seconds to wait. None means wait indefinitely.

        Returns:
            The next ChannelMessage delivered to this subscriber; None once it has
            unsubscribed.

        Raises:
            asyncio.TimeoutError: If timeout is exceeded before a message arrives.
        """
        if timeout is not None:
            return await asyncio.wait_for(self._queue.get(), timeout=timeout)
        return await self._queue.get()

    def try_receive(self) -> ChannelMessage | None:
        """Non-blocking receive. Returns None if no message is available."""
        try:
            return self._queue.get_nowait()
        except asyncio.QueueEmpty:
            return None

    def unsubscribe(self) -> None:
        """Remove this subscription from the broadcast channel, and end its wait."""
        self._channel.unsubscribe(self.subscriber_id)
        self._queue.put_nowait(None)

    @property
    def empty(self) -> bool:
        """Whether this subscriber has no pending messages."""
        return self._queue.empty()

    @property
    def qsize(self) -> int:
        """Approximate number of pending messages for this subscriber."""
        return self._queue.qsize()


class AgentChannel(BaseChannel):
    """Broadcast channel - all subscribers receive every message.

    Suitable for scenarios where multiple agents or components need to
    observe the same stream of messages (e.g., status updates, events).
    """

    def __init__(self, name: str, description: str = ""):
        super().__init__(name, description=description)
        self._subscribers: dict[str, asyncio.Queue[ChannelMessage | None]] = {}
        # Called at once when a message is in the queue of that subscriber.
        self._arrived: dict[str, Callable[[], None]] = {}

    @property
    def channel_type(self) -> str:
        return "broadcast"

    async def send(self, message: ChannelMessage) -> None:
        """Broadcast a message to all subscribers except the sender.

        They have it before it is recorded, and it is on disk when this returns.
        """
        message.channel = self.name
        await self._attach_quote(message)
        if self.before_send is not None:
            self.before_send(message)
        self.history.append(message)
        if len(self.history) > self._max_history:
            self.history = self.history[-self._max_history :]
        delivered = 0
        for sub_id, queue in list(self._subscribers.items()):
            if sub_id == message.sender:
                continue  # Don't echo back to sender
            queue.put_nowait(message)
            delivered += 1
            if (arrived := self._arrived.get(sub_id)) is not None:
                arrived()
        for write in self._fire_on_send(message):
            await asyncio.shield(asyncio.wrap_future(write))
        logger.debug(
            "Broadcast on '%s' to %d/%d subscribers from '%s'",
            self.name,
            delivered,
            len(self._subscribers),
            message.sender,
        )

    def subscribe(
        self, subscriber_id: str, arrived: Callable[[], None] | None = None
    ) -> ChannelSubscription:
        """Subscribe to this channel. Returns existing subscription if already subscribed.

        Args:
            subscriber_id: Unique identifier for the subscriber.
            arrived: Called at once whenever a message is there for it.

        Returns:
            A ChannelSubscription for receiving messages.
        """
        if arrived is not None:
            self._arrived[subscriber_id] = arrived
        if subscriber_id in self._subscribers:
            return ChannelSubscription(
                self, subscriber_id, self._subscribers[subscriber_id]
            )
        queue: asyncio.Queue[ChannelMessage | None] = asyncio.Queue()
        self._subscribers[subscriber_id] = queue
        logger.debug("Subscriber '%s' joined channel '%s'", subscriber_id, self.name)
        return ChannelSubscription(self, subscriber_id, queue)

    def unsubscribe(self, subscriber_id: str) -> None:
        """Remove a subscriber from this channel.

        Args:
            subscriber_id: The subscriber to remove.
        """
        self._arrived.pop(subscriber_id, None)
        if self._subscribers.pop(subscriber_id, None) is not None:
            logger.debug("Subscriber '%s' left channel '%s'", subscriber_id, self.name)

    @property
    def subscriber_count(self) -> int:
        """Number of active subscribers."""
        return len(self._subscribers)

    @property
    def empty(self) -> bool:
        """Whether all subscriber queues are empty."""
        return all(q.empty() for q in self._subscribers.values())

    @property
    def qsize(self) -> int:
        """Total pending messages across all subscriber queues."""
        return sum(q.qsize() for q in self._subscribers.values())


class ChannelRegistry:
    """Registry of named channels."""

    def __init__(self) -> None:
        self._channels: dict[str, BaseChannel] = {}

    def get_or_create(
        self,
        name: str,
        channel_type: str = "queue",
        maxsize: int = 0,
        description: str = "",
    ) -> BaseChannel:
        """Get an existing channel or create a new one.

        Args:
            name: The channel name.
            channel_type: Type of channel to create: "queue" or "broadcast".
                          Ignored if the channel already exists.
            maxsize: Maximum queue size for a newly created queue channel.
                     Ignored if the channel already exists or type is broadcast.
            description: Human-readable description of the channel's purpose.

        Returns:
            The existing or newly created channel.
        """
        if name not in self._channels:
            match channel_type:
                case "broadcast":
                    self._channels[name] = AgentChannel(name, description=description)
                case _:
                    self._channels[name] = SubAgentChannel(
                        name, maxsize=maxsize, description=description
                    )
            logger.debug("Created %s channel '%s'", channel_type, name)
        return self._channels[name]

    def get_channel_info(self) -> list[dict[str, str]]:
        """Get info about all registered channels for prompt injection.

        Returns:
            List of dicts with name, type, description for each channel.
        """
        return [
            {
                "name": ch.name,
                "type": ch.channel_type,
                "description": ch.description,
            }
            for ch in list(self._channels.values())
        ]

    def get(self, name: str) -> BaseChannel | None:
        """Get a channel by name, or None if it does not exist."""
        return self._channels.get(name)

    def list_channels(self) -> list[str]:
        """List all registered channel names."""
        return list(self._channels.keys())

    def remove(self, name: str) -> bool:
        """Remove a channel from the registry.

        Args:
            name: The channel name to remove.

        Returns:
            True if the channel existed and was removed, False otherwise.
        """
        if name in self._channels:
            del self._channels[name]
            logger.debug("Removed channel '%s'", name)
            return True
        return False


# Backward compatibility alias
Channel = SubAgentChannel


# get_channel_registry() has moved to kohakuterrarium.core.session to avoid
# a circular import (session.py imports ChannelRegistry from this module).
# Callers should import from kohakuterrarium.core.session directly.
