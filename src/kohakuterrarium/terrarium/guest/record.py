"""What a guest can read: the graph's channels and its own direct messages.

Both are channel records of the session file. A graph without a session keeps
them in memory for as long as the guest is there.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from operator import itemgetter
from typing import Any

from kohakuterrarium.core.channel import generate_message_id, short_id
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.external.hearing import WAIT_AT_MOST
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.guest.given import piece, told

#: Records of direct messages start with this, followed by the guest's record key.
DIRECT_PREFIX = "@direct/"
_CHUNK = 200

#: Records per channel.
Ends = dict[str, int]
#: A point in the record: ``store`` it counts in, ``ends`` read so far, time ``at``.
Cursor = dict[str, Any]


def now() -> float:
    """The time on the clock of channel messages, so that both can be put in order."""
    return datetime.now().timestamp()


class MemoryRows:
    """The channel-record calls of a session store, kept in memory."""

    def __init__(self) -> None:
        self.session_id = f"memory-{generate_message_id()}"
        self._rows: dict[str, list[dict]] = {}

    def channel_ends(self) -> Ends:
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
        content: str | list[dict[str, Any]],
        *,
        sender_id: str = "",
        reply_to: str = "",
    ) -> str:
        """Record one direct message to or from the guest; returns its id."""
        message_id = generate_message_id()
        row = {
            "sender": sender,
            "sender_id": sender_id or None,
            "content": content,
            "message_id": message_id,
            "metadata": {"to": to},
            "reply_to": reply_to or None,
            "ts": now(),
        }
        self._store.save_channel_message(self.direct, row)
        return message_id

    def save_heard(self, channel: str, message: dict[str, Any]) -> None:
        """Keep a channel message, with its ``ts``, of a graph without a session."""
        self.memory.save_channel_message(channel, message)

    def end(self) -> Cursor:
        """The point after everything recorded so far."""
        ends = {
            name: end
            for name, end in self._store.channel_ends().items()
            if name == self.direct or not name.startswith(DIRECT_PREFIX)
        }
        return {"store": self._store.session_id, "ends": ends, "at": now()}

    async def since(self, cursor: Cursor) -> tuple[list[dict[str, Any]], Cursor]:
        """Every message after ``cursor``, oldest first, and the point after them.

        A cursor of another store (the graph was merged or split) counts by time.
        """
        end = self.end()
        readable = self._readable(end["ends"])
        if cursor.get("store") == end["store"]:
            rows = await self._run(_rows_between, cursor.get("ends") or {}, readable)
            end["ends"] = {**(cursor.get("ends") or {}), **end["ends"]}
        else:
            after = float(cursor.get("at") or end["at"])
            rows = await self._run(_rows_back, readable, after, None)
        return await self._messages(rows), end

    async def history(
        self,
        *,
        after: float | None = None,
        last: int | None = None,
        channel: str = "",
        other: str = "",
    ) -> list[dict[str, Any]]:
        """Messages later than the time ``after``, or the ``last`` ones, or all.

        ``channel`` keeps those of one channel, ``other`` those that the guest and the one of
        this name wrote to each other.
        """
        ends = self._readable(self.end()["ends"])
        only = channel or (self.direct if other else "")
        if only:
            ends = {name: end for name, end in ends.items() if name == only}
        rows = await self._run(_rows_back, ends, after, last, other)
        messages = await self._messages(rows)
        return messages[-last:] if last else messages

    def _readable(self, ends: Ends) -> Ends:
        """The part of ``ends`` a creature with the guest's channels may read."""
        guest = self.creature
        if guest.is_privileged:
            return ends
        mine = {self.direct, *guest.listen_channels, *guest.send_channels}
        return {name: end for name, end in ends.items() if name in mine}

    async def piece(self, file: str, at: int) -> dict[str, Any]:
        """The bytes from ``at`` on of a file in a message the guest may read; ``file`` is
        its ``id`` there."""
        ref, _, number = file.partition(".")
        ends = self._readable(self.end()["ends"])
        row = await self._run(_row_of, ends, ref)
        if row is None or not number.isdecimal():
            raise NotFoundError(
                f"No message here has the file {file!r}. Take the id from the message: "
                "`kt-link read` prints it again."
            )
        content, agent = row.get("content"), self.creature.agent
        return await asyncio.to_thread(piece, content, int(number), at, agent)

    async def _messages(self, rows: list[tuple[str, dict]]) -> list[dict[str, Any]]:
        """In order of time; those of one channel stay in the order they came in."""
        if not rows:
            return []
        return await asyncio.to_thread(self._in_order, rows)

    def _in_order(self, rows: list[tuple[str, dict]]) -> list[dict[str, Any]]:
        latest: dict[str, float] = {}
        timed = []
        for channel, row in rows:
            message = self._message(channel, row)
            latest[channel] = max(latest.get(channel, 0.0), message["ts"])
            timed.append((latest[channel], message))
        return [message for _, message in sorted(timed, key=itemgetter(0))]

    def _message(self, channel: str, row: dict) -> dict[str, Any]:
        direct = channel == self.direct
        sender_id = row.get("sender_id") or ""
        message_id = row.get("message_id") or ""
        ref = short_id(message_id)
        text, files = told(row.get("content"), ref, self.creature.agent)
        return {
            "id": message_id,
            "ref": None if direct else ref,
            "ts": float(row.get("ts") or 0.0),
            "channel": None if direct else channel,
            "from": row.get("sender") or "",
            "to": (row.get("metadata") or {}).get("to") if direct else None,
            "text": text,
            "files": files,
            "reply_to": row.get("reply_to"),
            "quote": row.get("quote"),
            "own": sender_id == self.creature.creature_id,
        }


def _rows_between(store: Any, start: Ends, ends: Ends) -> list[tuple[str, dict]]:
    return [
        (name, row)
        for name, end in ends.items()
        if start.get(name, 0) < end
        for _, row in store.channel_rows(name, start.get(name, 0), end)
    ]


def _row_of(store: Any, ends: Ends, ref: str) -> dict | None:
    """The newest message of these channels with the short id ``ref``."""
    for name, end in ends.items():
        while end > 0:
            start = max(0, end - _CHUNK)
            for _, row in reversed(store.channel_rows(name, start, end)):
                if short_id(row.get("message_id") or "") == ref:
                    return row
            end = start
    return None


def _with(row: dict, other: str) -> bool:
    """Whether a direct message was written by or to ``other``."""
    return other in (row.get("sender"), (row.get("metadata") or {}).get("to"))


def _rows_back(
    store: Any, ends: Ends, after: float | None, last: int | None, other: str = ""
) -> list[tuple[str, dict]]:
    """Rows from the end of every channel back to a time or a count; with ``other`` the
    direct messages with that one."""
    found: list[tuple[str, dict]] = []
    for name, end in ends.items():
        mine: list[tuple[str, dict]] = []
        while end > 0 and (last is None or len(mine) < last):
            start = max(0, end - _CHUNK)
            rows = [row for _, row in store.channel_rows(name, start, end)]
            wanted = [
                r for r in rows if after is None or float(r.get("ts") or 0) > after
            ]
            mine[:0] = [(name, row) for row in wanted if not other or _with(row, other)]
            if after is not None and len(wanted) < len(rows):
                break
            end = start
        found += mine
    return found


def _for_later(agent: Any) -> set[str]:
    """The ids of the channel messages that ``agent`` does not read yet."""
    waiting = agent.reads_later.waiting().values()
    return {env.event.context["message_id"] for envs in waiting for env in envs}


async def next_messages(
    record: GuestRecord,
    cursor: Cursor,
    timeout: float,
    seated: Callable[[], bool],
    *,
    name: str = "",
    stays: bool = False,
    peek: bool = False,
) -> tuple[list[dict[str, Any]], Cursor]:
    """Messages of others after ``cursor``; waits up to ``timeout`` for the first.

    ``name`` is for :meth:`Hearing.hung_up`. ``stays``: something listens again after the turn these cause. ``peek``: the agent
    does not read them by this. Raises when the guest loses its seat meanwhile.
    Channel messages that are for later are not waited for until it is time; whoever
    asks without waiting gets them too.
    """
    agent = record.creature.agent
    deadline = asyncio.get_running_loop().time() + timeout
    agent.seen()
    with agent.hearing.listening(name, stays=stays) as this:
        while True:
            arrival = agent.arrival
            if not seated():
                raise NotFoundError("The guest is not in the session any more.")
            if this.gone:
                return [], cursor
            messages, end = await record.since(cursor)
            heard = set(record.creature.listen_channels)
            others = [
                m
                for m in messages
                if not m["own"] and (m["channel"] is None or m["channel"] in heard)
            ]
            left = deadline - asyncio.get_running_loop().time()
            later = _for_later(agent) if timeout > 0 else set()
            if others and later.issuperset(m["id"] for m in others):
                others, end = [], cursor
            else:
                cursor = end
            if others or left <= 0:
                this.news, this.full = bool(others), timeout >= WAIT_AT_MOST
                agent.seen()
                for one in others:
                    one["note"] = agent.noted(one["id"], keep=peek)
                if not peek:
                    agent.has_read(cursor["at"])
                    agent.reads_later.read_now({m["channel"] for m in others})
                return others, end
            try:
                await asyncio.wait_for(arrival.wait(), left)
            except asyncio.TimeoutError:
                pass
