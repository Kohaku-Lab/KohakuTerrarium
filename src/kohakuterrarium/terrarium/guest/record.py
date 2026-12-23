"""What a guest can read: the graph's channels and its own direct messages.

Both are channel records of the session file. A graph without a session keeps
them in memory for as long as the guest is there.
"""

import asyncio
import time
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.channel import generate_message_id
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.terrarium.creature.naming import record_key

#: Records of direct messages start with this, followed by the guest's record key.
DIRECT_PREFIX = "@direct/"
_CHUNK = 200

Cursor = dict[str, int]


class MemoryRows:
    """The channel-record calls of a session store, kept in memory."""

    def __init__(self) -> None:
        self._rows: dict[str, list[dict]] = {}

    def channel_ends(self) -> Cursor:
        return {name: len(rows) for name, rows in self._rows.items()}

    def channel_rows(
        self, channel: str, start: int, stop: int
    ) -> list[tuple[int, dict]]:
        rows = self._rows.get(channel, [])[start:stop]
        return list(enumerate(rows, start))

    def save_channel_message(self, channel: str, data: dict) -> str:
        self._rows.setdefault(channel, []).append(data)
        return data["message_id"]


@dataclass(frozen=True)
class GuestRecord:
    """Reads and writes the messages one guest may see."""

    creature: Any
    memory: MemoryRows

    @property
    def direct(self) -> str:
        return DIRECT_PREFIX + record_key(self.creature)

    @property
    def _store(self) -> Any:
        store = getattr(self.creature.agent, "session_store", None)
        return self.memory if store is None else store

    @property
    def in_memory(self) -> bool:
        return self._store is self.memory

    async def _run(self, fn: Any, *args: Any) -> Any:
        store = self._store
        run = getattr(store, "run", None)
        return await run(fn, store, *args) if callable(run) else fn(store, *args)

    def save_direct(
        self,
        sender: str,
        to: str,
        text: str,
        *,
        sender_id: str = "",
        reply_to: str = "",
    ) -> str:
        """Record one direct message to or from the guest; returns its id."""
        message_id = generate_message_id()
        row = {
            "sender": sender,
            "sender_id": sender_id or None,
            "content": text,
            "message_id": message_id,
            "metadata": {"to": to},
            "reply_to": reply_to or None,
            "ts": time.time(),
        }
        self._store.save_channel_message(self.direct, row)
        return message_id

    def save_heard(self, channel: str, sender: str, text: str, sender_id: str) -> None:
        """Keep a channel message of a graph that has no session."""
        self.memory.save_channel_message(
            channel,
            {
                "sender": sender,
                "sender_id": sender_id or None,
                "content": text,
                "message_id": generate_message_id(),
                "ts": time.time(),
            },
        )

    async def end(self) -> Cursor:
        """The point after everything recorded so far."""
        return {
            name: end
            for name, end in self._store.channel_ends().items()
            if name == self.direct or not name.startswith(DIRECT_PREFIX)
        }

    async def since(self, cursor: Cursor) -> tuple[list[dict[str, Any]], Cursor]:
        """Every message after ``cursor``, oldest first, and the point after them."""
        ends = await self.end()
        rows = await self._run(_rows_between, cursor, self._readable(ends))
        return self._messages(rows), {**cursor, **ends}

    async def history(
        self, *, after: float | None = None, last: int | None = None
    ) -> list[dict[str, Any]]:
        """Messages later than the time ``after``, or the ``last`` ones, or all."""
        ends = self._readable(await self.end())
        messages = self._messages(await self._run(_rows_back, ends, after, last))
        return messages[-last:] if last else messages

    def _readable(self, ends: Cursor) -> Cursor:
        """The part of ``ends`` a creature with the guest's channels may read."""
        guest = self.creature
        if guest.is_privileged:
            return ends
        mine = {self.direct, *guest.listen_channels, *guest.send_channels}
        return {name: end for name, end in ends.items() if name in mine}

    def _messages(self, rows: list[tuple[str, dict]]) -> list[dict[str, Any]]:
        messages = [self._message(channel, row) for channel, row in rows]
        return sorted(messages, key=lambda message: message["ts"])

    def _message(self, channel: str, row: dict) -> dict[str, Any]:
        direct = channel == self.direct
        sender_id = row.get("sender_id") or ""
        return {
            "id": row.get("message_id") or "",
            "ts": float(row.get("ts") or 0.0),
            "channel": None if direct else channel,
            "from": row.get("sender") or "",
            "to": (row.get("metadata") or {}).get("to") if direct else None,
            "text": render_content_text(row.get("content")),
            "reply_to": row.get("reply_to"),
            "own": sender_id == self.creature.creature_id,
        }


def _rows_between(store: Any, start: Cursor, ends: Cursor) -> list[tuple[str, dict]]:
    return [
        (name, row)
        for name, end in ends.items()
        if start.get(name, 0) < end
        for _, row in store.channel_rows(name, start.get(name, 0), end)
    ]


def _rows_back(
    store: Any, ends: Cursor, after: float | None, last: int | None
) -> list[tuple[str, dict]]:
    """Rows from the end of every channel back to a time or a count."""
    found: list[tuple[str, dict]] = []
    for name, end in ends.items():
        taken = 0
        while end > 0 and (last is None or taken < last):
            start = max(0, end - _CHUNK)
            rows = [row for _, row in store.channel_rows(name, start, end)]
            wanted = [
                r for r in rows if after is None or float(r.get("ts") or 0) > after
            ]
            found.extend((name, row) for row in wanted)
            taken += len(wanted)
            if after is not None and len(wanted) < len(rows):
                break
            end = start
    return found


async def next_messages(
    record: GuestRecord, cursor: Cursor, timeout: float
) -> tuple[list[dict[str, Any]], Cursor]:
    """Messages of others after ``cursor``; waits up to ``timeout`` for the first."""
    agent = record.creature.agent
    deadline = asyncio.get_running_loop().time() + timeout
    agent.begin_wait()
    try:
        while True:
            arrival = agent.arrival
            messages, cursor = await record.since(cursor)
            heard = set(record.creature.listen_channels)
            others = [
                m
                for m in messages
                if not m["own"] and (m["channel"] is None or m["channel"] in heard)
            ]
            left = deadline - asyncio.get_running_loop().time()
            if others or left <= 0:
                return others, cursor
            try:
                await asyncio.wait_for(arrival.wait(), left)
            except asyncio.TimeoutError:
                pass
    finally:
        agent.end_wait()
