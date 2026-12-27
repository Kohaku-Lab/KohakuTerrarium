"""Channel message history."""

import threading
import time
from collections.abc import Callable
from typing import Any

from kohakuterrarium.core.channel import is_message
from kohakuterrarium.session.store.events.counters import restore_suffix_counters
from kohakuterrarium.session.vault.io import key_text, read_values, scan_keys


def message_window(
    count: int, limit: int, position: int | None = None, *, around: bool = False
) -> range:
    """The places of ``limit`` of ``count`` messages: the last, or those at one.

    They end before ``position``, or lie on both sides of it with ``around``.
    """
    if position is None:
        position = count
    start = position - limit // 2 if around else position - limit
    start = max(0, start)
    return range(start, min(count, start + limit) if around else position)


class ChannelRecordsMixin:
    """Append-only channel messages with per-channel sequence keys."""

    # Opened by the handle part.
    channels: Any

    def _init_channels(self) -> None:
        self._channel_seq: dict[str, int] = {}
        # Held while a message takes its number and is written.
        self._channel_lock = threading.Lock()
        self._channel_subscribers: list[Callable[[], None]] = []

    def subscribe_channels(self, callback: Callable[[], None]) -> None:
        """Have ``callback`` called whenever channel messages were written."""
        self._channel_subscribers.append(callback)

    def unsubscribe_channels(self, callback: Callable[[], None]) -> None:
        """Remove a callback; one that is not registered is no error."""
        if callback in self._channel_subscribers:
            self._channel_subscribers.remove(callback)

    def _tell_channels(self) -> None:
        for told in tuple(self._channel_subscribers):
            told()

    def _restore_channel_counters(self) -> None:
        restore_suffix_counters(self.channels, ":m", self._channel_seq)

    def _next_channel_seq(self, channel: str) -> int:
        seq = self._channel_seq.get(channel, 0)
        self._channel_seq[channel] = seq + 1
        return seq

    def save_channel_message(self, channel: str, data: dict) -> str:
        """Append a channel message. Returns the key."""
        if "ts" not in data:
            data["ts"] = time.time()
        with self._channel_lock:
            seq = self._next_channel_seq(channel)
            key = f"{channel}:m{seq:06d}"
            self.channels[key] = data
        self.note_room_message(channel, seq, data)
        self._tell_channels()
        return key

    def put_channel_message(self, channel: str, seq: int, data: dict) -> None:
        """Write a message under the number it has in the file it is copied from."""
        with self._channel_lock:
            self.channels[f"{channel}:m{seq:06d}"] = data
            self._channel_seq[channel] = max(self._channel_seq.get(channel, 0), seq + 1)

    def append_channel_messages(self, channel: str, messages: list[dict]) -> list[int]:
        """Append messages of another store unchanged. Returns their sequences."""
        if not messages:
            return []
        with self._channel_lock:
            placed = [(self._next_channel_seq(channel), data) for data in messages]
            self.channels.put_many(
                [(f"{channel}:m{seq:06d}", data) for seq, data in placed]
            )
        self._tell_channels()
        return [seq for seq, _ in placed]

    def channel_ends(self) -> dict[str, int]:
        """The next sequence number of every physical channel."""
        with self._channel_lock:
            return dict(self._channel_seq)

    def channel_rows(
        self, channel: str, start: int, stop: int
    ) -> list[tuple[int, dict]]:
        """``(seq, message)`` of one physical channel for ``start <= seq < stop``."""
        seq_of = {f"{channel}:m{seq:06d}": seq for seq in range(start, stop)}
        rows = read_values(self.channels, list(seq_of), what="channel message")
        return [(seq_of[key], message) for key, message in rows]

    def get_channel_message_keys(self, channel: str) -> list[str]:
        """Ordered physical message keys in the channel's current rename view."""
        kept = dict(read_values(self.meta, ["channel_renames"], what="meta key"))
        records = kept.get("channel_renames") or []

        def view(name: str, before: int, upto: int | None = None) -> list[str]:
            prior = records[:before]
            start = max(
                (record["upto"] for record in prior if record["old"] == name),
                default=0,
            )
            last_outgoing = max(
                (index for index, record in enumerate(prior) if record["old"] == name),
                default=-1,
            )
            messages = []
            for index, record in enumerate(prior):
                if index > last_outgoing and record["new"] == name:
                    messages.extend(view(record["old"], index, record["upto"]))
            prefix = f"{name}:m"
            keys = [key_text(key) for key in scan_keys(self.channels, prefix)]
            keys = [
                key
                for key in keys
                if key[len(prefix) :].isascii() and key[len(prefix) :].isdigit()
            ]
            messages.extend(
                key
                for key in sorted(keys, key=lambda key: int(key[len(prefix) :]))
                if (seq := int(key[len(prefix) :])) >= start
                and (upto is None or seq < upto)
            )
            return messages

        return view(channel, len(records))

    def find_channel_message(
        self, channel: str, message_id: str
    ) -> tuple[str, dict] | None:
        """``(key, message)`` of a whole or short message id; the newest one counts."""
        keys = self.get_channel_message_keys(channel)[::-1]
        for key, row in read_values(self.channels, keys, what="channel message"):
            if isinstance(row, dict) and is_message(row.get("message_id"), message_id):
                return key, row
        return None

    def read_channel_messages(
        self, channel: str, limit: int, *, before: str = "", around: str = ""
    ) -> tuple[list[dict], bool, bool]:
        """Some messages, and whether there are older and newer ones.

        They are the last ones, those before a message id, or those around one;
        ids may be short. Raises ``KeyError`` when the channel lacks that message.
        """
        keys, position = self.get_channel_message_keys(channel), None
        if wanted := before or around:
            found = self.find_channel_message(channel, wanted)
            if found is None:
                raise KeyError(wanted)
            position = keys.index(found[0])
        places = message_window(len(keys), limit, position, around=bool(around))
        shown = keys[places.start : places.stop]
        rows = read_values(self.channels, shown, what="channel message")
        return [row for _, row in rows], places.start > 0, places.stop < len(keys)

    def get_channel_messages(self, channel: str) -> list[dict]:
        """Read channel history through rename records and name reuse boundaries."""
        return [
            value
            for _, value in read_values(
                self.channels,
                self.get_channel_message_keys(channel),
                what="channel message",
            )
        ]
