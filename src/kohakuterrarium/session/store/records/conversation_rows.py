"""The rows of saved conversations as they go into a copy of the session, and who follows them.

A row is named by its key in the ``messages`` table. The two marks that say how far a
conversation goes stand in the ``state`` table and are named ``s:<their key>``. In the order
of their names, a row comes after what it refers to.
"""

from collections.abc import Callable, Collection, Iterable
from typing import Any

from kohakuterrarium.core.memory.team.board import ROW_PREFIX
from kohakuterrarium.session.vault.io import key_text, scan_keys

_SEGMENT, _CONVERSATION, _MARK = "c:", "r:", "s:"
_MARKS = ("snapshot_event_id", "snapshot_branch")
# What stands in a row that is no longer needed.
_EMPTIED = b""


def is_conversation_row(name: str) -> bool:
    """Whether ``name`` is one of a row of saved conversations."""
    if name.startswith(_MARK):
        return _is_mark(name.removeprefix(_MARK))
    return name.startswith((_SEGMENT, _CONVERSATION))


def _is_mark(key: str) -> bool:
    agent, _, name = key.rpartition(":")
    return bool(agent) and name in _MARKS and not key.startswith(ROW_PREFIX)


def keeps_conversation_rows(store: Any) -> bool:
    """Whether the file of ``store`` has conversations in such rows (requires blocking)."""
    return store.conversation.segments is not None


def read_conversation_rows(
    store: Any, named: Collection[str] | None = None
) -> tuple[dict[str, bool], dict[str, Any]]:
    """Whether each of the ``named`` rows is there, and those that can be read.

    Without names, all that are there (requires blocking).
    """
    names = _all_names(store) if named is None else sorted(named)
    keys = [name for name in names if not name.startswith(_MARK)]
    found = dict(zip(keys, store.messages.get_many(keys, _EMPTIED)))
    damaged = store.messages.damaged
    there: dict[str, bool] = {}
    rows: dict[str, Any] = {}
    for name in names:
        if name.startswith(_MARK):
            key = name.removeprefix(_MARK)
            there[name] = key in store.state and _has_rows(store, key)
            value = store.state.get(key) if there[name] else None
            readable = key not in store.state.damaged
        else:
            value, readable = found[name], name not in damaged
            there[name] = not (readable and value == _EMPTIED)
        if there[name] and readable:
            rows[name] = value
    if named is None:
        there = {name: True for name, is_there in there.items() if is_there}
    return there, rows


def _all_names(store: Any) -> list[str]:
    names = map(key_text, scan_keys(store.messages))
    marks = (key for key in map(key_text, scan_keys(store.state)) if _is_mark(key))
    return sorted(
        [*filter(is_conversation_row, names), *(_MARK + key for key in marks)]
    )


def _has_rows(store: Any, mark: str) -> bool:
    agent = mark.rpartition(":")[0]
    return any(True for _ in scan_keys(store.messages, f"{_CONVERSATION}{agent}:"))


def write_conversation_row(store: Any, name: str, value: Any) -> None:
    """Write one row (requires blocking)."""
    if name.startswith(_MARK):
        store.state[name.removeprefix(_MARK)] = value
        return
    store.messages[name] = value
    store.checkpoints_replaced()


def delete_conversation_rows(store: Any, names: Iterable[str]) -> None:
    """Delete rows, but no segment that a conversation left here is made of
    (requires blocking)."""
    names = set(names)
    for key in {name.removeprefix(_MARK) for name in names if name.startswith(_MARK)}:
        store.state.delete(key)
    gone = [name for name in names if not name.startswith(_MARK)]
    kept = [name for name in _all_names(store) if name.startswith(_CONVERSATION)]
    left = store.messages.get_many([name for name in kept if name not in names], None)
    used = {
        _SEGMENT + part
        for row in left
        if isinstance(row, dict)
        for part in row.get("parts") or ()
        if isinstance(part, str)
    }
    if gone := [name for name in gone if name not in used]:
        store.messages.put_many([(name, _EMPTIED) for name in gone])
        store.checkpoints_replaced()


class ConversationRowsMixin:
    """Tell who follows the store which rows of its conversations were written."""

    def _init_conversation_rows(self) -> None:
        self._conversation_subscribers: list[Callable[[str], None]] = []

    def tell_conversation(self, names: Iterable[Any]) -> None:
        """Tell of the rows ``names``, written or emptied."""
        if not self._conversation_subscribers:
            return
        for name in filter(is_conversation_row, map(key_text, names)):
            for told in tuple(self._conversation_subscribers):
                told(name)

    def tell_marks(self, keys: Iterable[Any]) -> None:
        """Tell of the marks among the rows ``keys`` of the ``state`` table."""
        if self._conversation_subscribers:
            marks = filter(_is_mark, map(key_text, keys))
            self.tell_conversation(_MARK + key for key in marks)

    def subscribe_conversation(self, callback: Callable[[str], None]) -> None:
        """Have ``callback`` told the name of each such row from now on."""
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
    "write_conversation_row",
]
