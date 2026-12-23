"""Open the native tables backing a ``SessionStore``."""

from functools import partial
from pathlib import Path
from typing import Any

from kohakuvault import KVault

from kohakuterrarium.session.store.events.path_codec import coded_events, writes_nodes
from kohakuterrarium.session.store.lifecycle.table_policy import TablePolicy
from kohakuterrarium.session.store.records.storage import ConversationTable
from kohakuterrarium.session.vault.lenient import LenientTable
from kohakuterrarium.session.vault.pages import PAGE_SIZE
from kohakuterrarium.session.vault.read import open_read_table_or_absent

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


def _never() -> bool:
    return False


def open_store_tables(
    store: Any, path: str, *, read_only: bool, policy: dict[str, TablePolicy]
) -> None:
    """Assign every table on ``store``.

    Read-only tables never write: a table missing from the file reads as empty.
    """
    for name in TABLE_NAMES:
        options = policy[name].kvault_options()
        if read_only:
            # A read-only store may outlive a writer's start, so it shares the WAL.
            table = open_read_table_or_absent(
                Path(path), name, snapshot=False, **options
            )
        else:
            table = KVault(path, table=name, page_size=PAGE_SIZE, **options)
            table.enable_auto_pack()
        setattr(store, name, table)
    store.meta = LenientTable(store.meta)
    store.state = LenientTable(store.state)
    store.messages = LenientTable(store.messages)
    store.events = coded_events(
        store.events,
        store.event_paths,
        encodes=_never if read_only else partial(writes_nodes, store.meta),
    )
    store.conversation = ConversationTable(
        LenientTable(store.conversation), store.messages, store.meta
    )
