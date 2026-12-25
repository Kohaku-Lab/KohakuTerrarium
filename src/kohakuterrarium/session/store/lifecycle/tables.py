"""Open the native tables backing a ``SessionStore``."""

from collections.abc import Iterable
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.session.store.events.path_codec import coded_events, writes_nodes
from kohakuterrarium.session.store.lifecycle.table_policy import TablePolicy
from kohakuterrarium.session.store.records.conversation.storage import ConversationTable
from kohakuterrarium.session.store.records.secret_rows import (
    MOVED_KEY,
    SettingsTable,
    WatchedSettingsTable,
    move_secrets,
)
from kohakuterrarium.session.vault.held import HeldWrites
from kohakuterrarium.session.vault.lenient import LenientTable
from kohakuterrarium.session.vault.library import KVault
from kohakuterrarium.session.vault.pages import SESSION_PAGE_SIZE, ready_share
from kohakuterrarium.session.vault.read import open_read_table_or_absent
from kohakuterrarium.session.vault.watched import WatchedTable
from kohakuterrarium.utils.file.computer import opening_database
from kohakuterrarium.utils.file.share import on_share
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Open order; each table is assigned as soon as it opens so a failed open
# can release the ones before it.
TABLE_NAMES: tuple[str, ...] = (
    "meta",
    "state",
    "event_paths",
    "events",
    "channels",
    "subagents",
    "jobs",
    "conversation",
    "messages",
    "turn_rollup",
)


# What a table refers to is written before it: events name branch paths, and the
# marks in ``state`` say which conversation is saved. The rest follows in open order.
_WRITTEN_FIRST = ("event_paths", "events", "conversation", "messages")


def _never() -> bool:
    return False


def _tell_state(store: Any, keys: Iterable[Any]) -> None:
    store.tell_state(keys)
    store.tell_marks(keys)


def new_table(path: str, name: str, policy: dict[str, TablePolicy]) -> KVault:
    """Open one table to write to; it does not pack its values yet."""
    return KVault(
        path,
        table=name,
        page_size=SESSION_PAGE_SIZE,
        enable_wal=not on_share(path),
        **policy[name].kvault_options(),
    )


def open_store_tables(
    store: Any,
    path: str,
    *,
    read_only: bool,
    snapshot: bool = False,
    policy: dict[str, TablePolicy],
    writes: HeldWrites,
) -> None:
    """Assign every table on ``store``; those of a writable one belong to ``writes``.

    Read-only tables never write: a table missing from the file reads as empty.
    """
    if not read_only:
        ready_share(path)
    for name in TABLE_NAMES:
        if read_only:
            # One that may outlive a writer's start shares the WAL.
            table = open_read_table_or_absent(
                Path(path), name, snapshot=snapshot, **policy[name].kvault_options()
            )
            setattr(store, name, table)
            continue
        with opening_database(path):
            table = new_table(path, name, policy)
            # The first read; one that fails must leave the table to its store.
            setattr(store, name, table)
            table.enable_auto_pack()
    if not read_only:
        for name in sorted(TABLE_NAMES, key=lambda name: name not in _WRITTEN_FIRST):
            table = writes.table(
                getattr(store, name),
                name,
                buffers=name == "events",
                leads=name in _WRITTEN_FIRST,
            )
            setattr(store, name, table)
    store.meta = SettingsTable(store.meta)
    store.state = WatchedSettingsTable(store.state, partial(_tell_state, store))
    store.messages = WatchedTable(store.messages, store.tell_conversation)
    store.events = coded_events(
        store.events,
        store.event_paths,
        encodes=_never if read_only else partial(writes_nodes, store.meta),
    )
    store.conversation = ConversationTable(
        LenientTable(store.conversation), store.messages, store.meta
    )


def clean_settings(store: Any) -> None:
    """Take the secrets out of the settings that an earlier KT wrote into the file."""
    try:
        if move_secrets(store.meta.raw, store.state.raw):
            store.meta[MOVED_KEY] = True
    except Exception as exc:
        logger.warning("Settings of a session not cleaned", error=str(exc))
