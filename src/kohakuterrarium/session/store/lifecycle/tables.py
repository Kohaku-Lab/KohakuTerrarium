"""Open the native tables backing a ``SessionStore``."""

from collections.abc import Iterable
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.session.store.events.path_codec import coded_events, writes_nodes
from kohakuterrarium.session.store.records.conversation.runs import RunLines
from kohakuterrarium.session.store.records.conversation.storage import ConversationTable
from kohakuterrarium.session.store.records.secret_rows import (
    MOVED_KEY,
    SettingsTable,
    WatchedSettingsTable,
    move_secrets,
)
from kohakuterrarium.session.vault.held import HeldWrites
from kohakuterrarium.session.vault.lenient import LenientTable
from kohakuterrarium.session.vault.library import Vault, mapped_bytes
from kohakuterrarium.session.vault.pages import SESSION_PAGE_SIZE, ready_share
from kohakuterrarium.session.vault.read import open_read_file, read_table_or_absent
from kohakuterrarium.session.vault.watched import WatchedTable
from kohakuterrarium.utils.file.computer import opening_database
from kohakuterrarium.utils.file.share import on_share
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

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


# How each of them is made, by KohakuVault and where KT makes a file without it.
_NOTES_SQL = (
    "CREATE TABLE kohakuvault_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);"
)
TABLES_SQL = _NOTES_SQL + "".join(
    f"CREATE TABLE {name} (key BLOB PRIMARY KEY NOT NULL, value BLOB NOT NULL);"
    for name in TABLE_NAMES
)
# Memory of one open file, for the writer and for each of its readers. SQLite takes
# it as pages are touched.
_SIZES = {
    "cache_kb": 16384,
    "reader_cache_kb": 4096,
    "reader_idle_limit": 4,
}

# One commit writes all tables. Where damaged pages refuse one of them, those that may
# refer to it are left out as well: events name branch paths, and the marks in ``state`` say
# which conversation is saved.
_LEAD = ("event_paths", "events", "conversation", "messages")
# ``meta`` refers to none. First, it is not at the end of a new file, which a download
# that breaks off lacks: no session opens without its folder.
_FIRST = ("meta", *_LEAD)


def _never() -> bool:
    return False


def _tell_state(store: Any, keys: Iterable[Any]) -> None:
    store.tell_state(keys)
    store.tell_marks(keys)


def open_file(path: str) -> Vault:
    """Open the file of a session to write to; its tables open by name."""
    return Vault(
        path,
        page_size=SESSION_PAGE_SIZE,
        enable_wal=not on_share(path),
        mmap_size=mapped_bytes(path),
        **_SIZES,
    )


def open_store_tables(
    store: Any, path: str, *, read_only: bool, snapshot: bool, writes: HeldWrites
) -> None:
    """Assign the file and every table on ``store``; ``writes`` has the writable ones.

    Read-only tables never write: a table missing from the file reads as empty.
    """
    if read_only:
        # One that may outlive a writer's start shares the WAL.
        store._vault = open_read_file(
            Path(path), snapshot=snapshot, mmap_size=mapped_bytes(path), **_SIZES
        )
        for name in TABLE_NAMES:
            setattr(store, name, read_table_or_absent(store._vault, name))
    else:
        ready_share(path)
        with opening_database(path):
            store._vault = open_file(path)
            writes.open(store._vault)
            rest = [name for name in TABLE_NAMES if name not in _FIRST]
            for name in (*_FIRST, *rest):
                table = writes.table(
                    name, buffers=name == "events", leads=name in _LEAD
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
    store.lines = store.conversation.lines
    store.run_lines = RunLines(store.messages, store.lines)


def clean_settings(store: Any) -> None:
    """Take the secrets out of the settings that an earlier KT wrote into the file."""
    try:
        if move_secrets(store.meta.raw, store.state.raw):
            store.meta[MOVED_KEY] = True
    except Exception as exc:
        logger.warning("Settings of a session not cleaned", error=str(exc))
