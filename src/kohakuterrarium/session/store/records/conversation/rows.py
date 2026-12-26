"""Saved conversations as they go into a copy of the session, and who follows them.

``l:<agent>:<number>`` is a step of a conversation and ``c:<name>`` a segment, as they
stand in the ``messages`` table. ``r:<agent>`` is what an earlier KT saved of an agent's
conversation in one piece, which is only true together: its rows there and the marks in
the ``state`` table that say how far they go. In the order of their names, what is
referred to comes first.
"""

from collections.abc import Callable, Collection, Iterable
from typing import Any

from kohakuterrarium.core.memory.team.board import ROW_PREFIX
from kohakuterrarium.session.store.records.conversation.lines import (
    EMPTIED as _EMPTIED,
    PREFIX as LINE,
)
from kohakuterrarium.session.vault.io import key_text, scan_keys

_SEGMENT, _CONVERSATION = "c:", "r:"
_ALONE = (LINE, _SEGMENT)
_MARKS = ("snapshot_event_id", "snapshot_branch")


def is_conversation_row(name: str) -> bool:
    """Whether ``name`` is a step, a segment or the conversation of an agent."""
    return name.startswith((*_ALONE, _CONVERSATION))


def _name_of_row(key: str) -> str:
    """The name under which the row ``key`` of the ``messages`` table goes along."""
    return key.rpartition(":")[0] if key.startswith(_CONVERSATION) else key


def _name_of_mark(key: str) -> str | None:
    """The same for a row of the ``state`` table; None when it is no mark."""
    agent, _, mark = key.rpartition(":")
    is_mark = agent and mark in _MARKS and not key.startswith(ROW_PREFIX)
    return _CONVERSATION + agent if is_mark else None


def keeps_conversation_rows(store: Any) -> bool:
    """Whether the file of ``store`` has conversations in such rows (requires blocking)."""
    return store.conversation.segments is not None


def read_conversation_rows(
    store: Any, named: Collection[str] | None = None
) -> tuple[dict[str, bool], dict[str, Any]]:
    """Whether each of the ``named`` ones is there, and those that can be read.

    Without names, all that are there (requires blocking).
    """
    names = _all_names(store) if named is None else sorted(named)
    found = _read_alone(store, [n for n in names if n.startswith(_ALONE)])
    for name in names:
        if name not in found:
            found[name] = _read_conversation(store, name)
    there = {name: is_there for name, (is_there, _) in found.items()}
    if named is None:
        there = {name: True for name, is_there in there.items() if is_there}
    rows = {
        name: row
        for name, (is_there, row) in found.items()
        if is_there and row is not None
    }
    return there, rows


def _read_alone(store: Any, names: list[str]) -> dict[str, tuple[bool, Any]]:
    values = dict(zip(names, store.messages.get_many(names, _EMPTIED)))
    unread = store.messages.damaged & values.keys()
    there = {n: (value != _EMPTIED, value) for n, value in values.items()}
    return {n: (True, None) if n in unread else one for n, one in there.items()}


def _read_conversation(store: Any, name: str) -> tuple[bool, dict | None]:
    keys = _keys_of(store, name)
    rows = dict(zip(keys, store.messages.get_many(keys, _EMPTIED)))
    damaged = store.messages.damaged
    there = {k: row for k, row in rows.items() if k in damaged or row != _EMPTIED}
    if not there:
        return False, None
    marks = {mark: f"{name.removeprefix(_CONVERSATION)}:{mark}" for mark in _MARKS}
    saved = {m: store.state.get(key) for m, key in marks.items() if key in store.state}
    if damaged & there.keys() or store.state.damaged & set(marks.values()):
        return True, None
    slots = {key.rpartition(":")[2]: row for key, row in there.items()}
    return True, {"rows": slots, "marks": saved}


def _keys_of(store: Any, name: str) -> list[str]:
    """The keys of the rows of one agent, the emptied ones included."""
    keys = map(key_text, scan_keys(store.messages, f"{name}:"))
    return [key for key in keys if _name_of_row(key) == name]


def _all_names(store: Any) -> list[str]:
    names = map(_name_of_row, map(key_text, scan_keys(store.messages)))
    return sorted(set(filter(is_conversation_row, names)))


def write_conversation_row(store: Any, name: str, value: Any) -> None:
    """Write a step or a segment, or the conversation of an agent as one (requires
    blocking)."""
    if name.startswith(_ALONE):
        store.messages[name] = value
    else:
        _write_conversation(store, name, value["rows"], value["marks"])
    store.lines.forget()


def _write_conversation(
    store: Any, name: str, rows: dict[str, Any], marks: dict[str, Any]
) -> None:
    kept = {f"{name}:{slot}": row for slot, row in rows.items()}
    emptied = dict.fromkeys(_keys_of(store, name), _EMPTIED)
    agent = name.removeprefix(_CONVERSATION)
    with store.as_one():
        if every := {**emptied, **kept}:
            store.messages.put_many(list(every.items()))
        for mark in _MARKS:
            if mark in marks:
                store.state[f"{agent}:{mark}"] = marks[mark]
            else:
                store.state.pop(f"{agent}:{mark}", None)


def segments_of(value: Any) -> set[str]:
    """The names of the segments that the conversation of an agent is made of."""
    rows = value.get("rows", {}) if isinstance(value, dict) else {}
    return {
        _SEGMENT + part
        for row in rows.values()
        if isinstance(row, dict)
        for part in row.get("parts") or ()
        if isinstance(part, str)
    }


def delete_conversation_rows(store: Any, names: Iterable[str]) -> None:
    """Delete conversations and segments, but no segment that a conversation left here is
    made of (requires blocking)."""
    names = set(names)
    segments = {name for name in names if name.startswith(_SEGMENT)}
    steps = {name for name in names if name.startswith(LINE)}
    for name in names - segments - steps:
        _write_conversation(store, name, {}, {})
    keys = [key_text(key) for key in scan_keys(store.messages, _CONVERSATION)]
    used = segments_of({"rows": dict(enumerate(store.messages.get_many(keys, None)))})
    if gone := steps | segments - used:
        store.messages.put_many([(name, _EMPTIED) for name in gone])
    store.lines.forget()


class ConversationRowsMixin:
    """Tell who follows the store which rows of its conversations were written."""

    def _init_conversation_rows(self) -> None:
        self._conversation_subscribers: list[Callable[[str], None]] = []

    def tell_conversation(self, keys: Iterable[Any]) -> None:
        """Tell of the rows ``keys`` of the ``messages`` table, written or emptied."""
        if self._conversation_subscribers:
            self._tell(map(_name_of_row, map(key_text, keys)))

    def tell_marks(self, keys: Iterable[Any]) -> None:
        """Tell of the marks among the rows ``keys`` of the ``state`` table."""
        if self._conversation_subscribers:
            self._tell(filter(None, map(_name_of_mark, map(key_text, keys))))

    def _tell(self, names: Iterable[str]) -> None:
        for name in filter(is_conversation_row, dict.fromkeys(names)):
            for told in tuple(self._conversation_subscribers):
                told(name)

    def subscribe_conversation(self, callback: Callable[[str], None]) -> None:
        """Have ``callback`` told the name of each one written from now on."""
        self._conversation_subscribers.append(callback)

    def unsubscribe_conversation(self, callback: Callable[[str], None]) -> None:
        """Remove a callback; one that is not registered is no error."""
        if callback in self._conversation_subscribers:
            self._conversation_subscribers.remove(callback)


__all__ = [
    "ConversationRowsMixin",
    "delete_conversation_rows",
    "is_conversation_row",
    "keeps_conversation_rows",
    "read_conversation_rows",
    "segments_of",
    "write_conversation_row",
]
