"""Conversations stored as shared segments of messages (blocking I/O)."""

import pickle
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from copy import deepcopy
from dataclasses import dataclass, field
from functools import cache
from hashlib import blake2b
from typing import Any

from kohakuterrarium.session.vault.io import key_text, scan_keys
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Messages per segment, at fixed positions; a reader accepts any length.
GROUP = 32
# Packed bytes above which a group is cut further; a larger message stands alone.
LARGE = 64 * 1024
# How often a reader starts over when a writer replaced what it was reading.
ATTEMPTS = 5
_GONE = b""
# Fields of a row that only this module uses.
_OWN_FIELDS = frozenset({"parts", "at", "held", "count"})
_new_packer = deferred("kohakuvault:DataPacker")

# One stored piece: the name of a segment, or messages kept in the row itself.
Part = str | list


class MissingSegmentError(ValueError):
    """A row names a segment that the file does not hold."""


@cache
def _packer() -> Any:
    return _new_packer("msgpack")


def _pack(messages: list[dict]) -> tuple[str, Any]:
    """The name of a segment and the value stored under it."""
    try:
        value: Any = _packer().pack(messages)
        data = value
    except ValueError:
        # Values msgpack has no form for are left to the table's own packing.
        value, data = messages, pickle.dumps(messages)
    return blake2b(data, digest_size=16).hexdigest(), value


def _size(value: Any) -> int:
    """Packed bytes of a segment; one that msgpack has no form for stands alone."""
    return len(value) if isinstance(value, bytes) else LARGE + 1


def _unpack(value: Any) -> list[dict]:
    return _packer().unpack(value, 0) if isinstance(value, bytes) else value


@dataclass(slots=True)
class _Group:
    """The messages at one fixed position and the parts that store them."""

    messages: list[dict]
    parts: list[Part]


@dataclass(slots=True)
class _Row:
    """What the writer needs to know of one stored conversation."""

    path: list | None
    at: int
    names: list[str] = field(default_factory=list)


def _names(parts: Iterable[Part]) -> list[str]:
    return [part for part in parts if isinstance(part, str)]


class Segments:
    """Read and write whole conversations of one session file.

    ``c:<name>`` holds one segment under the hash of its content. ``r:<agent>:
    <slot>`` holds one conversation: the parts it is made of and what a
    checkpoint records about it. The row written last is the agent's latest.
    A row or segment that is no longer needed is emptied in the same commit
    that stops using it.
    """

    def __init__(self, table: Any) -> None:
        self._table = table
        self._rows: dict[str, dict[int, _Row]] | None = None
        self._used: Counter[str] = Counter()
        # The latest conversation of each agent as it was cut last.
        self._groups: dict[str, list[_Group]] = {}

    def forget(self) -> None:
        """Drop what is remembered; the next write reads the file again."""
        self._rows = None
        self._used.clear()
        self._groups.clear()

    # Reading

    def agents(self) -> list[str]:
        """Every agent with a stored row, in key order."""
        return list(dict.fromkeys(agent for agent, _, _ in self._stored("r:")))

    def holds(self, agent: str) -> bool:
        """Whether a conversation of ``agent`` is saved."""
        return any(row["held"] for row in self.rows(agent)[-1:])

    def _stored(self, prefix: str) -> Iterator[tuple[str, int, dict]]:
        keys = [key_text(key) for key in scan_keys(self._table, prefix)]
        for key, value in zip(keys, self._table.get_many(keys, None)):
            agent, _, slot = key[2:].rpartition(":")
            if isinstance(value, dict) and slot.isdigit():
                yield agent, int(slot), value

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
                out.append({**row, "messages": messages})
            if not broken:
                break
        return out

    def _messages(self, row: dict) -> list[dict]:
        names = _names(row["parts"])
        values = self._table.get_many([f"c:{name}" for name in names], _GONE)
        held = dict(zip(names, values))
        out: list[dict] = []
        for part in row["parts"]:
            if isinstance(part, str):
                if held[part] == _GONE:
                    raise MissingSegmentError(f"missing segment {part}")
                out += _unpack(held[part])
            else:
                out += part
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
        slot = dropped[0] if dropped else max(rows, default=-1) + 1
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
            **marks,
        }
        batch.append((f"r:{agent}:{slot:06d}", row))
        try:
            self._table.put_many(batch)
        except BaseException:
            self.forget()
            raise
        self._used = +self._used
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
            index = at // GROUP
            if index < len(before) and before[index].messages == part:
                groups.append(before[index])
            else:
                groups.append(_Group(deepcopy(part), self._parts(part, fresh)))
        return groups

    def _parts(self, messages: list[dict], fresh: dict[str, Any]) -> list[Part]:
        """Store one group: in one piece when it is small, else in several.

        The unfinished end of the last group stays in the row, so that a
        growing conversation leaves no outdated segments behind.
        """
        whole = len(messages) == GROUP
        name, value = _pack(messages)
        if _size(value) <= LARGE:
            return [self._name(name, value, fresh) if whole else deepcopy(messages)]
        parts: list[Part] = []
        run: list[dict] = []
        total = 0

        def end_run() -> None:
            nonlocal run, total
            if run:
                parts.append(self._name(*_pack(run), fresh))
            run, total = [], 0

        for message in messages:
            name, value = _pack([message])
            size = _size(value)
            if size > LARGE:
                end_run()
                parts.append(self._name(name, value, fresh))
                continue
            if total + size > LARGE:
                end_run()
            run.append(message)
            total += size
        if whole:
            end_run()
        elif run:
            parts.append(deepcopy(run))
        return parts

    def _name(self, name: str, value: Any, fresh: dict[str, Any]) -> str:
        if self._used[name] <= 0:
            fresh[name] = value
        return name

    def remove(self, agent: str) -> None:
        """Forget every conversation of ``agent``."""
        rows = self._index().pop(agent, {})
        released = Counter(name for row in rows.values() for name in row.names)
        self._used.subtract(released)
        batch = [(f"r:{agent}:{slot:06d}", _GONE) for slot in rows]
        batch += [(f"c:{n}", _GONE) for n in released if self._used[n] <= 0]
        self._used = +self._used
        self._groups.pop(agent, None)
        if batch:
            self._table.put_many(batch)
