"""Which rows of the ``state`` table belong to a copy of the session, and who follows them."""

import re
from collections.abc import Callable, Collection, Iterable
from typing import Any

from kohakuterrarium.core.config.settings import SETTINGS
from kohakuterrarium.core.memory.team.board import ROW_PREFIX
from kohakuterrarium.session.search.tables.previous_keys import is_previous_index_key
from kohakuterrarium.session.store.events.counters import (
    EXACT_EVENT_ID_KEY,
    MAX_EVENT_ID_KEY,
)
from kohakuterrarium.session.store.events.digests.store import is_digest_key
from kohakuterrarium.session.store.events.left import LEFT_PREFIX
from kohakuterrarium.session.store.records.conversation.snapshot import CHECKPOINT_STATE
from kohakuterrarium.session.store.records.pearls import PEARLS_BY_OTHERS_KEY
from kohakuterrarium.session.store.records.plugin_state import is_plugin_row
from kohakuterrarium.session.vault.io import key_text, read_values, scan_keys

# The messages of other machines that a session has taken in.
TAKEN_IN_KEY = "taken_in"
# Rows about the event log of one file and its last close.
_OF_THE_LOG = frozenset({MAX_EVENT_ID_KEY, EXACT_EVENT_ID_KEY, PEARLS_BY_OTHERS_KEY})
# The text of an answer that has no event yet.
_OPEN_TEXT = re.compile(r":open_text(:\d+)?\Z")
# The model a session is searched with: its provider, address and key name.
EMBEDDING_KEY = "embedding_config"
# Rows of a machine about its file, which another one makes for its own.
_OF_THE_MACHINE = frozenset({EMBEDDING_KEY, "summary:turns"})
# Rows ``<creature>:<name>``: the choices, which go in order with the events, and what
# describes the conversations and the damage of one file.
_NAMES_OF_ELSEWHERE = frozenset(
    {*SETTINGS, "branch_view", *CHECKPOINT_STATE, "noted_damage"}
)


def is_of_one_file(key: str) -> bool:
    """Whether the row ``key`` is true of its file only, so that no copy may have it."""
    return (
        key in _OF_THE_LOG
        or is_digest_key(key)
        or key.startswith(LEFT_PREFIX)
        or is_previous_index_key(key)
        or _OPEN_TEXT.search(key) is not None
    )


def belongs_to_copy(key: str) -> bool:
    """Whether the row ``key`` goes into a copy of the session on another machine.

    A row does, unless it is named here.
    """
    if is_plugin_row(key):
        return True
    # A copy reads the notes of the team out of the events.
    if key in _OF_THE_MACHINE or key.startswith(ROW_PREFIX):
        return False
    return not is_of_one_file(key) and (
        key.rpartition(":")[2] not in _NAMES_OF_ELSEWHERE
    )


def keys_for_copy(
    store: Any, *, named: Collection[str] | None = None
) -> dict[str, bool]:
    """Whether each of the ``named`` rows is there; without names, all that are."""
    if named is not None:
        return {key: key in store.state for key in named if belongs_to_copy(key)}
    return {
        key: True
        for key in map(key_text, scan_keys(store.state))
        if belongs_to_copy(key)
    }


def rows_for_copy(store: Any, keys: Iterable[str] | None = None) -> dict[str, Any]:
    """The rows ``keys``, or all that belong to a copy, as far as they can be read.

    Which messages were taken in stands last: a copy that knows a message as taken in
    has the message.
    """
    wanted = [key for key, there in keys_for_copy(store, named=keys).items() if there]
    wanted.sort(key=lambda key: key == TAKEN_IN_KEY)
    return dict(read_values(store.state, wanted, what="kept state"))


class StateRowsMixin:
    """Tell who follows the store which rows of the ``state`` table were written."""

    def _init_state_rows(self) -> None:
        self._state_subscribers: list[Callable[[str], None]] = []

    def tell_state(self, keys: Iterable[Any]) -> None:
        """Tell of the rows ``keys``, written or deleted, that belong to a copy."""
        if not self._state_subscribers:
            return
        for key in map(key_text, keys):
            if belongs_to_copy(key):
                for told in tuple(self._state_subscribers):
                    told(key)

    def subscribe_state(self, callback: Callable[[str], None]) -> None:
        """Have ``callback`` told the key of each such row from now on."""
        self._state_subscribers.append(callback)

    def unsubscribe_state(self, callback: Callable[[str], None]) -> None:
        """Remove a callback; one that is not registered is no error."""
        if callback in self._state_subscribers:
            self._state_subscribers.remove(callback)


__all__ = [
    "EMBEDDING_KEY",
    "TAKEN_IN_KEY",
    "StateRowsMixin",
    "belongs_to_copy",
    "is_of_one_file",
    "keys_for_copy",
    "rows_for_copy",
]
