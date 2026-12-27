"""What a reader asks of a channel: what is new, what was decided, who said something."""

import re
import threading
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.core.channel import plain_text
from kohakuterrarium.session.vault.io import key_text, read_prefix, read_values

# In the metadata of a message that settles something.
DECISION = "decision"
# Rows of the ``state`` table. ``room:read:<channel>``: the message up to which the user
# has read it. ``room:decided:<message id>``: ``[whether the user calls it a decision,
# when they said so]``.
READ_PREFIX = "room:read:"
DECIDED_PREFIX = "room:decided:"
USER_SENDER = "human"
TEXT_CHARS = 300
FOUND_BEFORE = 60
_CALLS_USER = re.compile(
    rf"(?<![A-Za-z0-9._@/])@{USER_SENDER}(?![A-Za-z0-9_-])", re.IGNORECASE
)


def by_user(message: dict[str, Any]) -> bool:
    """Whether the user wrote it: only creatures have a sender id."""
    return message.get("sender") == USER_SENDER and not message.get("sender_id")


def to_user(message: dict[str, Any]) -> bool:
    """Whether a creature speaks to the user: by name, or by answering a message of theirs."""
    if by_user(message):
        return False
    quote = message.get("quote")
    answers = isinstance(quote, dict) and by_user(quote)
    return answers or bool(_CALLS_USER.search(_text_of(message)))


def is_decision(message: dict[str, Any]) -> bool:
    """Whether a recorded message is marked as one that settles something."""
    metadata = message.get("metadata")
    return isinstance(metadata, dict) and bool(metadata.get(DECISION))


def _dated(value: Any) -> tuple[bool, float]:
    """What a row of ``DECIDED_PREFIX`` says; an early one has no time."""
    if isinstance(value, (list, tuple)):
        return bool(value[0]), float(value[1])
    return bool(value), 0.0


def newer_mark(one: Sequence[Any], other: Sequence[Any]) -> Sequence[Any]:
    """The later of two ``(decided, at)``; of one time, the one that is a decision."""
    return max(one, other, key=lambda mark: (mark[1], mark[0]))


def _text_of(message: dict[str, Any]) -> str:
    content = message.get("content")
    text = plain_text(content) if isinstance(content, list) else str(content or "")
    return " ".join(text.split())


def _shown(message: dict[str, Any], text: str) -> dict[str, Any]:
    """What a list shows of a message."""
    return {
        "message_id": message.get("message_id") or "",
        "sender": message.get("sender") or "",
        "sender_id": message.get("sender_id") or "",
        "ts": float(message.get("ts") or 0),
        "text": text,
    }


def _around(text: str, at: int) -> str:
    """The part of a long ``text`` that begins a little before place ``at``."""
    start = max(0, at - FOUND_BEFORE)
    end = start + TEXT_CHARS
    return ("…" if start else "") + text[start:end] + ("…" if end < len(text) else "")


@dataclass
class _Room:
    """The messages of one channel in order, as short rows by key."""

    stamp: Any = None
    rows: dict[str, dict[str, Any]] = field(default_factory=dict)
    # The keys of those their writer sent as a decision.
    decided: set[str] = field(default_factory=set)
    # The keys of those that speak to the user.
    to_user: set[str] = field(default_factory=set)


class RoomRecordsMixin:
    """Reads the channels of a session the way someone who follows them does.

    Everything but the marks of a message being saved runs on the store's thread.
    """

    # Opened by the handle part and kept by the channel part.
    state: Any
    channels: Any

    def _init_rooms(self) -> None:
        self._rooms: dict[str, _Room] = {}
        self._room_lock = threading.Lock()

    # ── reading ──────────────────────────────────────────────────────

    def _room(self, channel: str) -> _Room:
        """The rows of a channel, with those that came since the last call."""
        stamp = (
            self.channel_ends().get(channel, 0),
            len(self.meta.get("channel_renames", None) or ()),
        )
        with self._room_lock:
            room = self._rooms.setdefault(channel, _Room())
            if room.stamp == stamp:
                return room
            keys = self.get_channel_message_keys(channel)
            fresh = [key for key in keys if key not in room.rows]
            for key, message in read_values(
                self.channels, fresh, what="channel message"
            ):
                if not isinstance(message, dict):
                    continue
                room.rows[key] = _shown(message, _text_of(message)[:TEXT_CHARS])
                if is_decision(message):
                    room.decided.add(key)
                if to_user(message):
                    room.to_user.add(key)
            room.rows = {key: room.rows[key] for key in keys if key in room.rows}
            room.decided &= room.rows.keys()
            room.to_user &= room.rows.keys()
            room.stamp = stamp
            return room

    def room_state(self, channel: str) -> dict[str, Any]:
        """``last`` message, how many are ``new`` from which on, how many of them speak
        ``to_you``, and what was decided last.

        A channel nobody read here yet counts as read up to its last message.
        """
        room = self._room(channel)
        rows = list(room.rows.values())
        unread = self._unread(channel, rows)
        news = [row for row in unread if not by_user(row)]
        calling = {room.rows[key]["message_id"] for key in room.to_user}
        decided = self._decided(room)
        return {
            "last": rows[-1] if rows else None,
            "new": len(news),
            "first_new": news[0]["message_id"] if news else "",
            "to_you": sum(row["message_id"] in calling for row in news),
            "decisions": len(decided),
            "decided_last": decided[-1]["message_id"] if decided else "",
        }

    def _decided(self, room: _Room) -> list[dict[str, Any]]:
        marks = self.room_marks()
        return [
            row
            for key, row in room.rows.items()
            if marks.get(row["message_id"], key in room.decided)
        ]

    def room_marks(self) -> dict[str, bool]:
        """What the user said of messages: whether each settles something, by its id."""
        return {one: decided for one, (decided, _at) in self.dated_marks().items()}

    def dated_marks(self) -> dict[str, tuple[bool, float]]:
        """:meth:`room_marks`, each with when the user said it, 0 when that is unknown."""
        return {
            key_text(key).removeprefix(DECIDED_PREFIX): _dated(value)
            for key, value in read_prefix(self.state, DECIDED_PREFIX)
        }

    def take_marks(self, marks: Mapping[str, Sequence[Any]]) -> bool:
        """Take in what the user said of messages elsewhere, where that is newer.

        ``marks`` are as :meth:`dated_marks` gives them; whether there was any. Of two
        of one time the one that says it is a decision counts.
        """
        known = self.dated_marks()
        newer = {
            f"{DECIDED_PREFIX}{one}": [bool(decided), float(at)]
            for one, (decided, at) in marks.items()
            if one not in known or newer_mark(known[one], (decided, at)) != known[one]
        }
        for key, mark in newer.items():
            self.state[key] = mark
        if newer:
            self.tell_state(list(newer))
        return bool(newer)

    def _unread(self, channel: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        place = self._read_place(channel)
        if place is None:
            if rows:
                self._set_place(channel, rows[-1])
            return []
        for at in range(len(rows) - 1, -1, -1):
            if rows[at]["message_id"] == place["id"] or rows[at]["ts"] < place["ts"]:
                return rows[at + 1 :]
        return rows

    def room_decisions(self, channel: str) -> list[dict[str, Any]]:
        """The messages that settled something, newest first."""
        return self._decided(self._room(channel))[::-1]

    def with_decisions(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Recorded messages; ``decided`` says of each that its writer or the user
        marked whether it settles something now."""
        marks = self.room_marks()
        told = []
        for message in messages:
            decided = marks.get(message.get("message_id"), is_decision(message))
            if decided or is_decision(message):
                message = {**message, "decided": decided}
            told.append(message)
        return told

    def find_in_room(
        self, channel: str, words: str, limit: int
    ) -> tuple[list[dict[str, Any]], bool]:
        """The newest messages with every one of ``words``, and whether there are more.

        A word may be in the text or be who wrote it.
        """
        wanted = words.casefold().split()
        found: list[dict[str, Any]] = []
        for message in self._messages_backwards(channel) if wanted else ():
            text = _text_of(message)
            folded = text.casefold()
            sender = str(message.get("sender") or "").casefold()
            if not all(word in folded or word in sender for word in wanted):
                continue
            if len(found) == limit:
                return found, True
            places = [at for word in wanted if (at := folded.find(word)) >= 0]
            found.append(_shown(message, _around(text, min(places, default=0))))
        return found, False

    def _messages_backwards(self, channel: str) -> Iterator[dict[str, Any]]:
        keys = self.get_channel_message_keys(channel)[::-1]
        for _key, message in read_values(self.channels, keys, what="channel message"):
            if isinstance(message, dict):
                yield message

    # ── marks ────────────────────────────────────────────────────────

    def _read_place(self, channel: str) -> dict[str, Any] | None:
        """The place under the name of the channel, or the one it had before."""
        for name in (channel, *self._former_names(channel)):
            place = self.state.get(f"{READ_PREFIX}{name}", None)
            if isinstance(place, dict):
                return place
        return None

    def _former_names(self, channel: str) -> list[str]:
        names, name = [], channel
        for record in reversed(self.meta.get("channel_renames", None) or ()):
            if record.get("new") == name:
                name = record["old"]
                names.append(name)
            elif record.get("old") == name:
                break
        return names

    def _set_place(self, channel: str, message: dict[str, Any] | None) -> None:
        place = {"id": "", "ts": 0.0}
        if message is not None:
            place = {
                "id": message.get("message_id") or "",
                "ts": float(message.get("ts") or 0),
            }
        key = f"{READ_PREFIX}{channel}"
        self.state[key] = place
        self.tell_state([key])

    def note_room_message(self, channel: str, seq: int, message: dict) -> None:
        """Begin to count what is new in a channel; the user has read up to their own."""
        if by_user(message):
            self._set_place(channel, message)
        elif seq == 0 and self._read_place(channel) is None:
            self._set_place(channel, None)

    def read_room(self, channel: str, message_id: str = "") -> bool:
        """The user has read up to a message, or all; whether that is further than before."""
        rows = list(self._room(channel).rows.values())
        if message_id:
            at = next(
                (i for i, row in enumerate(rows) if row["message_id"] == message_id), -1
            )
            rows = rows[: at + 1]
        if not rows or rows[-1] not in self._unread(channel, list(rows)):
            return False
        self._set_place(channel, rows[-1])
        return True

    def decide_message(
        self, channel: str, message_id: str, decided: bool, at: float
    ) -> bool:
        """Mark a recorded message as one that settles something, or take the mark away.

        ``at`` is when the user said so, in seconds since the epoch.
        """
        found = self.find_channel_message(channel, message_id)
        if found is None:
            return False
        key = f"{DECIDED_PREFIX}{found[1]['message_id']}"
        self.state[key] = [decided, at]
        self.tell_state([key])
        return True


__all__ = [
    "DECIDED_PREFIX",
    "DECISION",
    "READ_PREFIX",
    "RoomRecordsMixin",
    "by_user",
    "is_decision",
]
