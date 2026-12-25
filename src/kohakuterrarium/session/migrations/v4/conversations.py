"""Store the saved conversations of a session as shared segments."""

from typing import Any

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.conversation.segments import Segments
from kohakuterrarium.session.store.records.conversation.snapshot import (
    SavedConversations,
    is_records_key,
    saved_agents,
    unreadable_rows,
)
from kohakuterrarium.session.vault.io import key_text, scan_keys
from kohakuterrarium.session.vault.lenient import is_damage
from kohakuterrarium.session.vault.library import KohakuVaultError
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import report_progress

logger = get_logger(__name__)


def _alike(one: Any, other: Any) -> bool:
    """Whether two stored values mean the same: the packing may turn a tuple into a list."""
    if isinstance(one, (list, tuple)) and isinstance(other, (list, tuple)):
        return len(one) == len(other) and all(map(_alike, one, other))
    if isinstance(one, dict) and isinstance(other, dict):
        return one.keys() == other.keys() and all(
            _alike(value, other[key]) for key, value in one.items()
        )
    # A number that is no number differs from itself.
    return one == other or (one != one and other != other)


def _cut(segments: Segments, agent: str, saved: SavedConversations) -> bool:
    """Write ``saved`` as segments; whether it reads back as the same."""
    try:
        saved.write_segments(segments, agent)
        return _alike(segments.records(agent), saved.records) and _alike(
            segments.latest(agent), saved.latest
        )
    except Exception as error:
        if isinstance(error, (OSError, KohakuVaultError)) and not is_damage(error):
            # A full disk or a busy file says nothing about the conversation.
            raise
        logger.warning("Conversation not converted", agent=agent, error=str(error))
        # Without a saved conversation it is put together from the events.
        segments.forget()
        lost = SavedConversations([], None, saved.recorded, True)
        lost.write_segments(segments, agent)
        return False


def cut_conversations(store: SessionStore) -> list[str]:
    """Replace every whole conversation in ``store`` by segments.

    Returns the creatures whose conversation could not be read in full or reads
    back differently. ``store`` itself still reads the old form.
    """
    segments = Segments(store.messages)
    agents = saved_agents(store)
    changed = []
    for agent in agents:
        report_progress("migrating")
        saved = SavedConversations.of(store, agent)
        if not _cut(segments, agent, saved) or unreadable_rows(store, agent):
            changed.append(agent)
    for key in map(key_text, scan_keys(store.state)):
        if is_records_key(key):
            store.state.delete(key)
    for agent in agents:
        store.conversation.delete(agent)
    return changed
