"""Conversations stored as shared segments of messages (blocking I/O)."""

import pickle
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from copy import deepcopy
from dataclasses import dataclass, field
from functools import cache
from hashlib import blake2b
from typing import Any

from kohakuterrarium.session.store.records.conversation.key_order import (
    keep_message_order,
    message_in_order,
)
from kohakuterrarium.session.vault.io import key_text, scan_keys
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Messages per segment, at fixed positions; a reader accepts any length.
GROUP = 32
# Packed bytes above which a group is cut further; a larger message stands alone. No
# more than this much of a conversation is written again with every save.
LARGE = 12 * 1024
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


def _pack(messages: list[dict]) -> tuple[str, Any]:
    """The name of a segment and the value stored under it."""
    messages = _to_keep(messages)
    try:
        value: Any = _packer().pack(messages)
        data = value
    except ValueError:
        # Values msgpack has no form for are left to the table's own packing.
        value, data = messages, pickle.dumps(messages)
    return blake2b(data, digest_size=16).hexdigest(), value


def _to_keep(messages: list[dict]) -> list[dict]:
    return [keep_message_order(message) for message in messages]


def _size(value: Any) -> int:
    """Packed bytes of a segment; one that msgpack has no form for stands alone."""
    return len(value) if isinstance(value, bytes) else LARGE + 1


def _unpack(value: Any) -> list[dict] | None:
    """The messages of a segment; None when its content is damaged."""
    try:
        found = _packer().unpack(value, 0) if isinstance(value, bytes) else value
    except Exception as error:
        logger.warning("Damaged conversation segment", error=str(error))
        return None
    whole = isinstance(found, list) and all(isinstance(m, dict) for m in found)
    return [message_in_order(m) for m in found] if whole else None


def _in_row(messages: list[dict]) -> list[dict]:
    """Messages to keep in the row itself, detached from the conversation."""
    return deepcopy(_to_keep(messages))


@dataclass(slots=True)
class _Group:
    """The messages at one fixed position and the parts that store them."""

    messages: list[dict]
    parts: list[Part]
    # How many of the messages each part holds.
    held: list[int]

    def stored_in(self, messages: list[dict]) -> int:
        """How many parts stay as they are when the group becomes ``messages``."""
        if messages[: len(self.messages)] != self.messages:
            return 0
        named = [isinstance(part, str) for part in self.parts]
        return named.index(False) if False in named else len(named)


@dataclass(slots=True)
class _Row:
    """What the writer needs to know of one stored conversation."""

    path: list | None
    at: int
    names: list[str] = field(default_factory=list)


def _row_name(key: str) -> tuple[str, int]:
    """Agent and slot of the row stored under ``key``; the slot is -1 for no row."""
    agent, _, slot = key[2:].rpartition(":")
    return agent, int(slot) if slot.isdigit() else -1


def _names(parts: Iterable[Part]) -> list[str]:
    return [part for part in parts if isinstance(part, str)]


class Segments:
    """Read and write whole conversations of one session file.

    ``c:<name>`` holds one segment under the hash of its content. ``r:<agent>:
    <slot>`` holds one conversation: the parts it is made of and what a
    checkpoint records about it. The row written last is the agent's latest.
    A row or segment that is no longer needed is emptied in the same commit
    that stops using it. A damaged row stays in the file: rows written after it
    list its slot under ``lost``.
    """

    def __init__(self, table: Any) -> None:
        self._table = table
        self._rows: dict[str, dict[int, _Row]] | None = None
        self._used: Counter[str] = Counter()
        # The latest conversation of each agent as it was cut last.
        self._groups: dict[str, list[_Group]] = {}
        # Segments that could not be read; saving their messages writes them anew.
        self._unread: set[str] = set()

    def forget(self) -> None:
        """Drop what is remembered; the next write reads the file again."""
        self._rows = None
        self._used.clear()
        self._groups.clear()

    # Reading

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

    def written(self, agent: str) -> list[dict]:
        """The messages last saved here, detached; not to be changed."""
        groups = self._groups.get(agent, [])
        return [message for group in groups for message in group.messages]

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

    # Writing

    def _index(self) -> dict[str, dict[int, _Row]]:
        if self._rows is None:
            self._rows = {}
            self._used.clear()
            for agent, slot, row in self._stored("r:"):
                kept = _Row(row["path"], row["at"], _names(row["parts"]))
                self._rows.setdefault(agent, {})[slot] = kept
                self._used.update(kept.names)
        return self._rows

    def save(
        self,
        agent: str,
        messages: list[dict] | None,
        *,
        path: list | None = None,
        keep: Callable[[list], bool] = lambda path: False,
        **marks: Any,
    ) -> None:
        """Store ``messages`` as the latest conversation of ``agent``.

        Rows whose path ``keep`` refuses are dropped, and a row without a path
        always is. ``messages`` of None records that nothing is saved.
        """
        rows = self._index().setdefault(agent, {})
        dropped = [s for s, r in rows.items() if r.path is None or not keep(r.path)]
        lost = self._lost(agent)
        slot = dropped[0] if dropped else max({*rows, *lost}, default=-1) + 1
        fresh: dict[str, Any] = {}
        groups = self._cut(messages or [], self._groups.get(agent, []), fresh)
        parts: list[Part] = []
        for group in groups:
            parts += group.parts
        new = _Row(path, max((r.at for r in rows.values()), default=0) + 1)
        new.names = _names(parts)
        released = Counter(n for s in dropped for n in rows[s].names)
        self._used.update(new.names)
        self._used.subtract(released)
        batch = [(f"c:{name}", value) for name, value in fresh.items()]
        batch += [(f"c:{n}", _GONE) for n in released if self._used[n] <= 0]
        batch += [(f"r:{agent}:{s:06d}", _GONE) for s in dropped[1:]]
        row = {
            "path": path,
            "at": new.at,
            "held": messages is not None,
            "parts": parts,
            "count": len(messages or []),
            **({"lost": sorted(lost)} if lost else {}),
            **marks,
        }
        batch.append((f"r:{agent}:{slot:06d}", row))
        try:
            self._table.put_many(batch)
        except BaseException:
            self.forget()
            raise
        self._used = +self._used
        self._unread -= fresh.keys()
        for old in dropped:
            del rows[old]
        rows[slot] = new
        self._groups[agent] = groups

    def _cut(
        self, messages: list[dict], before: list[_Group], fresh: dict[str, Any]
    ) -> list[_Group]:
        """Cut at fixed positions, reusing every group that did not change."""
        groups = []
        for at in range(0, len(messages), GROUP):
            part = messages[at : at + GROUP]
            old = before[at // GROUP] if at // GROUP < len(before) else None
            if old is not None and old.messages == part:
                groups.append(old)
                continue
            group = _Group(deepcopy(part), [], [])
            if old is not None and (kept := old.stored_in(part)):
                group.parts, group.held = old.parts[:kept], old.held[:kept]
            self._store_group(group, part, fresh)
            groups.append(group)
        return groups

    def _store_group(
        self, group: _Group, messages: list[dict], fresh: dict[str, Any]
    ) -> None:
        """Add the parts still missing: one when the group is small, else several.

        The unfinished end of the last group stays in the row, so that a
        growing conversation leaves no outdated segments behind.
        """
        whole = len(messages) == GROUP
        if not group.parts:
            name, value = _pack(messages)
            if _size(value) <= LARGE:
                group.parts = [
                    self._name(name, value, fresh) if whole else _in_row(messages)
                ]
                group.held = [len(messages)]
                return
        run: list[dict] = []
        total = 0

        def add(part: Part, count: int) -> None:
            group.parts.append(part)
            group.held.append(count)

        def end_run() -> None:
            nonlocal run, total
            if run:
                add(self._name(*_pack(run), fresh), len(run))
            run, total = [], 0

        for message in messages[sum(group.held) :]:
            name, value = _pack([message])
            size = _size(value)
            if size > LARGE:
                end_run()
                add(self._name(name, value, fresh), 1)
                continue
            if total + size > LARGE:
                end_run()
            run.append(message)
            total += size
        if whole:
            end_run()
        elif run:
            add(_in_row(run), len(run))

    def _name(self, name: str, value: Any, fresh: dict[str, Any]) -> str:
        if self._used[name] <= 0 or name in self._unread:
            fresh[name] = value
        return name

    def remove(self, agent: str) -> None:
        """Forget every conversation of ``agent``."""
        rows = self._index().pop(agent, {})
        released = Counter(name for row in rows.values() for name in row.names)
        self._used.subtract(released)
        slots = {*rows, *self._lost(agent)}
        batch = [(f"r:{agent}:{slot:06d}", _GONE) for slot in slots]
        batch += [(f"c:{n}", _GONE) for n in released if self._used[n] <= 0]
        self._used = +self._used
        self._groups.pop(agent, None)
        if not batch:
            return
        try:
            self._table.put_many(batch)
        except BaseException:
            self.forget()
            raise
