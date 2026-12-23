"""Store the saved conversations of a session as shared segments."""

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.segments import Segments
from kohakuterrarium.session.store.records.snapshot import (
    SavedConversations,
    is_records_key,
    saved_agents,
)
from kohakuterrarium.session.vault.io import key_text, scan_keys
from kohakuterrarium.utils.progress import report_progress


def cut_conversations(store: SessionStore) -> None:
    """Replace every whole conversation in ``store`` by segments.

    Each creature's conversations are read back and compared before any old
    row goes; a difference raises. ``store`` itself still reads the old form.
    """
    segments = Segments(store.messages)
    agents = saved_agents(store)
    for agent in agents:
        report_progress("migrating")
        saved = SavedConversations.of(store, agent)
        saved.write_segments(segments, agent)
        if (
            segments.records(agent) != saved.records
            or segments.latest(agent) != saved.latest
        ):
            raise ValueError(f"the converted conversation of {agent!r} differs")
    for key in map(key_text, scan_keys(store.state)):
        if is_records_key(key):
            store.state.delete(key)
    for agent in agents:
        store.conversation.delete(agent)
