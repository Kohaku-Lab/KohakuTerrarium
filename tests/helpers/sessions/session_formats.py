"""Bring a session file into an older format, or change what it has saved."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.conversation.snapshot import (
    SavedConversations,
    saved_agents,
)

Change = Callable[[list], list]


def store_whole(
    path: str | Path, version: int = 3, change: Change = lambda messages: messages
) -> None:
    """Rewrite the closed v4 file at ``path`` as a v2 or v3 one.

    ``change`` is applied to every saved list of messages.
    """
    store = SessionStore(path)
    try:
        saved = {
            name: SavedConversations.of(store, name) for name in saved_agents(store)
        }
        events = list(store.events.items())
        store.messages.clear()
        store.meta["format_version"] = version
    finally:
        store.close(update_status=False)
    store = SessionStore(path)
    try:
        assert store.conversation.segments is None
        if version < 3:
            store.events.put_many(events)
            store.event_paths.clear()
        for name, kept in saved.items():
            records = [{**r, "messages": change(r["messages"])} for r in kept.records]
            latest = None if kept.latest is None else change(kept.latest)
            replace(kept, records=records, latest=latest).write(store, name)
    finally:
        store.close(update_status=False)


def rewrite_records(
    store: SessionStore, agent: str, change: Callable[[dict], None]
) -> None:
    """Apply ``change`` to every checkpoint of ``agent`` and store the result."""
    saved = SavedConversations.of(store, agent)
    for record in saved.records:
        change(record)
    saved.write(store, agent)
