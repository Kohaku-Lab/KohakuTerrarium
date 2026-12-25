"""Bring the channel messages of a worker's session to the controller's copy.

A message keeps its channel and number, so that sending one again changes nothing
and the rename records of the session name the same places in both files.
"""

from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from kohakuterrarium.session.store import SessionStore

# A message for the copy, and the question what the copy holds.
CHANNEL_TYPE = "channel"
ASK_KEY = "channels"

# Messages read from the store at once.
_BATCH = 64

Read = Callable[[Callable[[SessionStore], Any]], Awaitable[Any]]


def channel_marks(store: SessionStore) -> dict[str, list[Any]]:
    """Per channel, how many messages the store has, and the id and time of the last."""
    return {
        name: [end, *_mark_before(store, name, end)]
        for name, end in store.channel_ends().items()
    }


def message_mark(message: Any) -> list[Any]:
    """What a message is told apart by: its id and time."""
    known = isinstance(message, Mapping)
    return [message.get("message_id"), message.get("ts")] if known else []


def _mark_before(store: SessionStore, name: str, end: int) -> list[Any]:
    rows = store.channel_rows(name, end - 1, end)
    return message_mark(rows[0][1] if rows else None)


def _held_of(store: SessionStore, marks: Mapping[str, list[Any]]) -> dict[str, int]:
    """How much of each channel a copy with these ``marks`` has as the store does."""
    return {
        name: end if _mark_before(store, name, end) == last else 0
        for name, (end, *last) in marks.items()
    }


def keep_channel_message(store: SessionStore, body: Mapping[str, Any]) -> None:
    """Write a message that a worker sent into the copy (blocking)."""
    name, seq, data = body.get("channel"), body.get("seq"), body.get("data")
    if isinstance(name, str) and type(seq) is int and seq >= 0:
        if name and isinstance(data, dict):
            store.put_channel_message(name, seq, data)


class ChannelTee:
    """Sends a copy the channel messages it lacks.

    ``ask`` returns what the copy holds, None from a controller that takes no channel
    messages. ``read`` runs a function on the store, ``send`` delivers one message.
    """

    def __init__(
        self,
        ask: Callable[[], Awaitable[Mapping[str, list[Any]] | None]],
        read: Read,
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        self._ask, self._read, self._send = ask, read, send
        self.forget()

    def forget(self) -> None:
        """Ask again what the copy holds before anything more is sent."""
        # Per channel, how many messages the copy has; None until it was asked.
        self._held: dict[str, int] | None = None
        self._is_taken = True

    def lacks(self, ends: Mapping[str, int]) -> bool:
        """Whether something of a store with these ``ends`` is still to be sent."""
        held = self._held or {}
        return self._is_taken and any(
            held.get(name, 0) < end for name, end in ends.items()
        )

    async def send_missed(self) -> None:
        """Send every message the store has and the copy does not."""
        ends = await self._read(lambda store: store.channel_ends())
        if not self.lacks(ends):
            return
        if self._held is None:
            marks = await self._ask()
            if marks is None:
                self._is_taken = False
                return
            self._held = await self._read(lambda store: _held_of(store, marks))
        for name, end in ends.items():
            while (start := self._held.get(name, 0)) < end:
                stop = min(start + _BATCH, end)
                rows = await self._read(
                    lambda store: store.channel_rows(name, start, stop)
                )
                for seq, data in rows:
                    await self._send({"channel": name, "seq": seq, "data": data})
                self._held[name] = stop


__all__ = [
    "ASK_KEY",
    "CHANNEL_TYPE",
    "ChannelTee",
    "channel_marks",
    "keep_channel_message",
    "message_mark",
]
