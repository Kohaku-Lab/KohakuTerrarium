"""What a machine and its host call the parts of a session that is mirrored."""

from collections.abc import Mapping
from typing import Any

from kohakuterrarium.core.config.settings import saved_settings
from kohakuterrarium.session.conversation.continuation import saved_branch_views
from kohakuterrarium.session.own.copies import known_to_tell
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.guests import GUESTS
from kohakuterrarium.session.store.records.questions import OPEN_QUESTIONS

NAMESPACE = "terrarium.session.sync"

# In the last message of a session whose program crashed: its metadata and choices.
KEPT = "kept"
# Beside the metadata a tee sends: the branch shown of each creature, and its settings.
VIEWS_KEY = "branch_views"
SETTINGS_KEY = "creature_settings"


def told_meta(store: SessionStore) -> dict[str, Any]:
    """The metadata of a session, what is chosen for its creatures and what is known."""
    meta = store.load_meta()
    return meta | choices_of(store) | known_to_tell(meta, store.path)


def choices_of(store: SessionStore) -> dict[str, Any]:
    """Which branch each creature shows, its settings, what it asks the user, and who
    visits the session from outside."""
    return {
        VIEWS_KEY: saved_branch_views(store),
        SETTINGS_KEY: saved_settings(store),
        OPEN_QUESTIONS: store.open_questions_noted(),
        GUESTS: store.guests_noted(),
    }


def _last_event(store: SessionStore, name: str, end: int) -> list[Any]:
    """The id and time of the last of the ``end`` first events of ``name``."""
    event = store.get_events_at_seqs(name, [end - 1]).get(end - 1) or {}
    return [event.get("event_id"), event.get("ts")]


def event_ends(store: SessionStore) -> dict[str, list[Any]]:
    """Per namespace, how many events the store has, and the id and time of the last."""
    return {
        name: [end, *_last_event(store, name, end)]
        for name, end in store.event_ends().items()
    }


def continues(store: SessionStore, ends: Mapping[str, list[Any]]) -> bool:
    """Whether the store holds everything a mirror with these ``ends`` does."""
    return all(
        _last_event(store, name, end) == last for name, (end, *last) in ends.items()
    )


def split_key(key: str) -> tuple[str, int]:
    """The namespace and sequence number of an event key."""
    agent, _, seq = key.rpartition(":e")
    return agent, int(seq)


__all__ = [
    "KEPT",
    "NAMESPACE",
    "SETTINGS_KEY",
    "VIEWS_KEY",
    "choices_of",
    "continues",
    "event_ends",
    "split_key",
    "told_meta",
]
