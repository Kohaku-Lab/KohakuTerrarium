"""Conversations stored as shared segments of messages (blocking I/O)."""

from collections.abc import Callable, Iterable, Iterator
from functools import cache
from typing import Any

from kohakuterrarium.session.store.records.conversation.key_order import (
    message_in_order,
)
from kohakuterrarium.session.vault.io import key_text, scan_keys
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How often a reader starts over when a writer replaced what it was reading.
ATTEMPTS = 5
_GONE = b""
# Fields of a row that only this module uses.
_OWN_FIELDS = frozenset({"parts", "at", "held", "count", "lost"})
_new_packer = deferred("kohakuvault:DataPacker")

# One stored piece: the name of a segment, or messages kept in the row itself.
Part = str | list


class MissingSegmentError(ValueError):
    """A row names a segment that the file does not hold."""


class DamagedSegmentError(ValueError):
    """A row names a segment whose content cannot be read."""


@cache
def _packer() -> Any:
    return _new_packer("msgpack")


def _unpack(value: Any) -> list[dict] | None:
    """The messages of a segment; None when its content is damaged."""
    try:
        found = _packer().unpack(value, 0) if isinstance(value, bytes) else value
    except Exception as error:
        logger.warning("Damaged conversation segment", error=str(error))
        return None
    whole = isinstance(found, list) and all(isinstance(m, dict) for m in found)
    return [message_in_order(m) for m in found] if whole else None


def _row_name(key: str) -> tuple[str, int]:
    """Agent and slot of the row stored under ``key``; the slot is -1 for no row."""
    agent, _, slot = key[2:].rpartition(":")
    return agent, int(slot) if slot.isdigit() else -1


def _names(parts: Iterable[Part]) -> list[str]:
    return [part for part in parts if isinstance(part, str)]


class Segments:
    """The whole conversations that an earlier KT saved in a session of this format.

    ``c:<name>`` holds one segment under the hash of its content. ``r:<agent>:
    <slot>`` holds one conversation: the parts it is made of and what a
    checkpoint records about it. The row written last is the agent's latest.
    A row or segment that is no longer needed is emptied in the same commit
    that stops using it. A damaged row stays in the file: rows written after it
    list its slot under ``lost``.
    """

    def __init__(self, table: Any) -> None:
        self._table = table
        # Segments that could not be read.
        self._unread: set[str] = set()

    def agents(self) -> list[str]:
        """Every agent with a stored row, damaged or not, in key order."""
        keys = [key_text(key) for key in scan_keys(self._table, "r:")]
        names = {agent for agent, _, _ in self._stored("r:")}
        names |= {agent for agent, _ in self._damaged_rows()}
        return [
            a for a in dict.fromkeys(_row_name(key)[0] for key in keys) if a in names
        ]

    def holds(self, agent: str) -> bool:
        """Whether a conversation of ``agent`` is saved."""
        held = any(row["held"] for row in self.rows(agent)[-1:])
        return held and not self.latest_is_lost(agent)

    def _damaged_rows(self) -> set[tuple[str, int]]:
        """Agent and slot of the damaged rows met so far."""
        damaged = getattr(self._table, "damaged", ())
        return {_row_name(key) for key in damaged if key.startswith("r:")}

    def _lost(self, agent: str) -> set[int]:
        return {slot for name, slot in self._damaged_rows() if name == agent}

    def latest_is_lost(self, agent: str) -> bool:
        """Whether a damaged row may be the one ``agent`` saved last."""
        rows = self.rows(agent)
        known = rows[-1].get("lost", ()) if rows else ()
        return bool(self._lost(agent) - set(known))

    def unreadable(self, agent: str) -> list[str]:
        """Keys of the damaged rows and segments met in ``agent``'s conversations."""
        names = {name for row in self.rows(agent) for name in _names(row["parts"])}
        found = [f"r:{agent}:{slot:06d}" for slot in self._lost(agent)]
        return sorted(found + [f"c:{name}" for name in names & self._unread])

    def _stored(self, prefix: str) -> Iterator[tuple[str, int, dict]]:
        keys = [key_text(key) for key in scan_keys(self._table, prefix)]
        for key, value in zip(keys, self._table.get_many(keys, None)):
            agent, slot = _row_name(key)
            if isinstance(value, dict) and slot >= 0:
                yield agent, slot, value

    def rows(self, agent: str) -> list[dict]:
        """The agent's stored rows without their messages, oldest first."""
        found = [row for name, _, row in self._stored(f"r:{agent}:") if name == agent]
        return sorted(found, key=lambda row: row["at"])

    def records(self, agent: str) -> list[dict]:
        """Every checkpoint of ``agent`` with its messages, oldest first."""
        found = self._assembled(
            lambda: [row for row in self.rows(agent) if row["path"] is not None]
        )
        return [{k: v for k, v in r.items() if k not in _OWN_FIELDS} for r in found]

    def latest(self, agent: str) -> list[dict] | None:
        """The messages of the conversation saved last."""
        found = self._assembled(lambda: self.rows(agent)[-1:])
        if self.latest_is_lost(agent):
            return None
        return found[0]["messages"] if found and found[0]["held"] else None

    def _assembled(self, read: Callable[[], list[dict]]) -> list[dict]:
        for attempt in range(ATTEMPTS):
            out, broken = [], False
            for row in read():
                try:
                    messages = self._messages(row)
                except MissingSegmentError as error:
                    broken = True
                    if attempt == ATTEMPTS - 1:
                        logger.warning("Unreadable conversation", error=str(error))
                    continue
                except DamagedSegmentError as error:
                    logger.warning("Unreadable conversation", error=str(error))
                    continue
                out.append({**row, "messages": messages})
            if not broken:
                break
        return out

    def _messages(self, row: dict) -> list[dict]:
        names = _names(row["parts"])
        values = self._table.get_many([f"c:{name}" for name in names], _GONE)
        held = dict(zip(names, values))
        damaged = getattr(self._table, "damaged", ())
        out: list[dict] = []
        for part in row["parts"]:
            if not isinstance(part, str):
                out += [message_in_order(message) for message in part]
                continue
            messages = None
            if f"c:{part}" not in damaged:
                if held[part] == _GONE:
                    self._unread.add(part)
                    raise MissingSegmentError(f"missing segment {part}")
                messages = _unpack(held[part])
            if messages is None:
                self._unread.add(part)
                raise DamagedSegmentError(f"damaged segment {part}")
            out += messages
            self._unread.discard(part)
        if len(out) != row["count"]:
            raise MissingSegmentError(f"{len(out)} of {row['count']} messages")
        return out

    def remove(self, agent: str) -> None:
        """Forget every conversation of ``agent``, and the segments that no other has."""
        rows = {(name, slot): row for name, slot, row in self._stored("r:")}
        own = {
            name
            for (of, _), row in rows.items()
            for name in _names(row["parts"])
            if of == agent
        }
        others = {
            name
            for (of, _), row in rows.items()
            for name in _names(row["parts"])
            if of != agent
        }
        slots = {slot for of, slot in rows if of == agent} | self._lost(agent)
        gone = [f"r:{agent}:{slot:06d}" for slot in sorted(slots)]
        gone += [f"c:{name}" for name in sorted(own - others)]
        if gone:
            self._table.put_many([(key, _GONE) for key in gone])
