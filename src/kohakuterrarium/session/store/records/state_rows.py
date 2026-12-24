"""Which rows of the ``state`` table belong to a copy of the session, and who follows them."""

from collections.abc import Callable, Collection, Iterable
from typing import Any

from kohakuterrarium.core.agent.history.settings import SETTINGS
from kohakuterrarium.core.memory.team.board import ROW_PREFIX
from kohakuterrarium.session.run_state import RUN_PREFIX
from kohakuterrarium.session.search.tables.previous_keys import is_previous_index_key
from kohakuterrarium.session.store.events.counters import (
    EXACT_EVENT_ID_KEY,
    MAX_EVENT_ID_KEY,
)
from kohakuterrarium.session.store.events.digest_store import is_digest_key
from kohakuterrarium.session.store.records.plugin_state import is_plugin_row
from kohakuterrarium.session.store.records.resume_point import POINT_KEY
from kohakuterrarium.session.store.records.snapshot import CHECKPOINT_STATE
from kohakuterrarium.session.typed_inputs import TYPED_PREFIX
from kohakuterrarium.session.vault.io import key_text, read_values, scan_keys

# Rows of a file about itself, which its copy makes for itself.
_OF_THE_FILE = frozenset(
    {
        MAX_EVENT_ID_KEY,
        EXACT_EVENT_ID_KEY,
        POINT_KEY,
        "embedding_config",
        "summary:turns",
    }
)
# Rows that begin like this: team notes, which a copy reads out of the events, and
# what a process was doing, which is true on its own machine.
_OF_ELSEWHERE = (ROW_PREFIX, RUN_PREFIX, TYPED_PREFIX)
# Rows ``<creature>:<name>``: the choices, which go in order with the events, and what
# describes the conversations and the damage of one file.
_NAMES_OF_ELSEWHERE = frozenset(
    {*SETTINGS, "branch_view", *CHECKPOINT_STATE, "noted_damage", "open_text"}
)
_OPEN_TEXT_PIECE = ":open_text:"


def belongs_to_copy(key: str) -> bool:
    """Whether the row ``key`` goes into a copy of the session on another machine.

    A row does, unless it is named here.
    """
    if is_plugin_row(key):
        return True
    if key in _OF_THE_FILE or key.startswith(_OF_ELSEWHERE):
        return False
    if is_digest_key(key) or is_previous_index_key(key):
        return False
    return key.rpartition(":")[2] not in _NAMES_OF_ELSEWHERE and (
        _OPEN_TEXT_PIECE not in key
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
    """The rows ``keys``, or all that belong to a copy, as far as they can be read."""
    wanted = [key for key, there in keys_for_copy(store, named=keys).items() if there]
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


__all__ = ["StateRowsMixin", "belongs_to_copy", "keys_for_copy", "rows_for_copy"]
