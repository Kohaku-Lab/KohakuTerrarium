"""What travels to a copy of a session row by row, and how each kind is kept."""

from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.session.drives.rows import (
    delete_drive_rows,
    is_drive_row,
    read_drive_rows,
    write_drive_row,
)
from kohakuterrarium.session.state_sync.values import MOST_BYTES
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.conversation_rows import (
    delete_conversation_rows,
    is_conversation_row,
    keeps_conversation_rows,
    read_conversation_rows,
    segments_of,
    write_conversation_row,
)
from kohakuterrarium.session.store.records.state_rows import (
    belongs_to_copy,
    keys_for_copy,
    rows_for_copy,
)

# Whether each row is there, and those that can be read.
Kept = tuple[dict[str, bool], dict[str, Any]]
# A message with its pictures can be this long.
_LONGEST_MESSAGE = 48 * 1024 * 1024


def _any(store: SessionStore) -> bool:
    return True


def _none(row: Any) -> Iterable[str]:
    return ()


@dataclass(frozen=True)
class Shelf:
    """One kind of rows beside the records. The functions require blocking.

    ``read`` gets the names of rows, or None for all that belong to a copy.
    """

    what: str
    # The type of the message that compares; ``<type>_piece`` brings a part of a row.
    type: str
    belongs: Callable[[str], bool]
    read: Callable[[SessionStore, Collection[str] | None], Kept]
    write: Callable[[SessionStore, str, Any], None]
    delete: Callable[[SessionStore, Iterable[str]], None]
    # Whether a file has such rows at all, which can depend on its format.
    takes: Callable[[SessionStore], bool] = _any
    # The length of the longest text of a row that is sent.
    most: int = MOST_BYTES
    # The rows that the value of a row names.
    refers: Callable[[Any], Iterable[str]] = _none

    @property
    def piece_type(self) -> str:
        return f"{self.type}_piece"


def _read_state(store: SessionStore, named: Collection[str] | None) -> Kept:
    return keys_for_copy(store, named=named), rows_for_copy(store, named)


def _write_state(store: SessionStore, key: str, value: Any) -> None:
    store.state[key] = value


def _delete_state(store: SessionStore, keys: Iterable[str]) -> None:
    for key in keys:
        store.state.delete(key)


STATE = Shelf(
    "kept state", "state", belongs_to_copy, _read_state, _write_state, _delete_state
)
DRIVES = Shelf(
    "drives",
    "drives",
    is_drive_row,
    read_drive_rows,
    write_drive_row,
    delete_drive_rows,
)
CONVERSATIONS = Shelf(
    "conversations",
    "conversation",
    is_conversation_row,
    read_conversation_rows,
    write_conversation_row,
    delete_conversation_rows,
    keeps_conversation_rows,
    _LONGEST_MESSAGE,
    segments_of,
)
SHELVES = (STATE, DRIVES, CONVERSATIONS)

__all__ = ["CONVERSATIONS", "DRIVES", "SHELVES", "STATE", "Kept", "Shelf"]
