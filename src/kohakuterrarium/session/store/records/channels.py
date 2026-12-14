"""Channel message history."""

import time
from typing import Any

from kohakuterrarium.session.store.events.flush import insert_fts_rows
from kohakuterrarium.session.store.events.counters import restore_suffix_counters
from kohakuterrarium.session.vault.io import key_text, read_values, scan_keys


class ChannelRecordsMixin:
    """Append-only channel messages with per-channel sequence keys."""

    # Tables opened by the handle part.
    channels: Any
    fts: Any

    def _init_channels(self) -> None:
        self._channel_seq: dict[str, int] = {}

    def _restore_channel_counters(self) -> None:
        restore_suffix_counters(self.channels, ":m", self._channel_seq)

    def _next_channel_seq(self, channel: str) -> int:
        seq = self._channel_seq.get(channel, 0)
        self._channel_seq[channel] = seq + 1
        return seq

    def save_channel_message(self, channel: str, data: dict) -> str:
        """Append a channel message. Returns the key."""
        seq = self._next_channel_seq(channel)
        key = f"{channel}:m{seq:06d}"
        if "ts" not in data:
            data["ts"] = time.time()
        self.channels[key] = data

        content = data.get("content", "")
        # The channel row commits now, so its FTS row does too.
        if self.fts is not None and isinstance(content, str) and len(content) > 10:
            insert_fts_rows(
                self.fts,
                [
                    (
                        content,
                        {
                            "channel_key": key,
                            "channel": channel,
                            "sender": data.get("sender", ""),
                            "type": "channel",
                        },
                    )
                ],
            )
        return key

    def get_channel_message_keys(self, channel: str) -> list[str]:
        """Ordered physical message keys in the channel's current rename view."""
        self.channels.flush_cache()
        records = self.load_meta().get("channel_renames", [])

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
