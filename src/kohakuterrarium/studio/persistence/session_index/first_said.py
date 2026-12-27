"""What was said first in a session: what lists call one that has no name.

What was recorded is only ever added to, so a caller that keeps ``heard`` has every
event looked at once: ``{creature: [next sequence, text, by, way]}``.
"""

from collections.abc import Callable, Iterable, Mapping
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.core.conversation.locator import is_summary
from kohakuterrarium.session.history.speaker import Said
from kohakuterrarium.session.readonly.conversation import said_with
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index.exchange import (
    first_words,
    is_prompt,
    messages_of,
    primary_agent,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# The events of a creature from a sequence number on, each with its own.
EventsFrom = Callable[[str, int], Iterable[tuple[int, Any]]]
# What was heard of the stores that are open.
_heard_of: WeakKeyDictionary[SessionStore, dict[str, list]] = WeakKeyDictionary()


def is_same_session(row: Mapping[str, Any], meta: Mapping[str, Any]) -> bool:
    """Whether the index row ``row`` is of the session of ``meta``."""
    return row.get("conversation_id") == (meta.get("conversation_id") or None)


def heard_before(row: Mapping[str, Any] | None, meta: Mapping[str, Any]) -> dict:
    """``heard`` of the index row of the session of ``meta``; empty for another session."""
    if not row or not is_same_session(row, meta):
        return {}
    return dict(row.get("heard") or {})


def first_said(
    meta: dict[str, Any],
    conversation: Callable[[str], Any],
    events: EventsFrom,
    limit: int = 200,
    heard: dict[str, list] | None = None,
) -> str:
    """The first words of the user to the primary creature of a session, else to another
    one, else the first order somebody else gave.

    ``conversation`` returns the messages of a creature and ``events`` what was recorded
    of it, in order; that is read only for a beginning that a compaction took out, and
    from where ``heard`` ends, which is brought up to date.
    """
    primary, order = primary_agent(meta), ""
    heard = {} if heard is None else heard
    others = [name for name in meta.get("agents") or [] if name != primary]
    for agent in [primary, *others] if primary else []:
        try:
            messages = _messages(conversation, agent)
            said = _first_of(messages, lambda: _recorded(events, agent, heard, limit))
            if said.text and said.by_user:
                return said.text[:limit]
            cleared = messages is not None and not any(map(is_prompt, messages))
            if agent == primary and cleared:
                if _recorded(events, agent, heard, limit).text:
                    return ""
        except Exception as exc:  # noqa: BLE001 - it is listed without a name too
            logger.warning("What was said first is unreadable", error=str(exc))
            continue
        order = order or said.text[:limit]
    return order


def _first_of(messages: list | None, recorded: Callable[[], Said]) -> Said:
    """The first words to one creature, see :func:`first_words`."""
    kept = messages is not None and not _is_compacted(messages)
    before = Said("") if kept else recorded()
    if before.text and before.by_user:
        return before
    later = first_words(messages)
    return later if (later.text and later.by_user) or not before.text else before


def _recorded(
    events: EventsFrom, agent: str, heard: dict[str, list], limit: int
) -> Said:
    """:func:`first_words` of what was recorded, going on where ``heard`` ends."""
    upto, *words = heard.get(agent) or (0, "", "", "")
    found = Said(*words)
    if found.text and found.by_user:
        return found
    for seq, event in events(agent, upto):
        upto = seq + 1
        if not isinstance(event, dict) or event.get("type") != "user_input":
            continue
        said = first_words([{**event, "role": "user"}])
        if said.text and (said.by_user or not found.text):
            found = Said(said.text[:limit], said.by, said.way)
            if said.by_user:
                break
    heard[agent] = [upto, found.text, found.by, found.way]
    return found


def first_said_in(
    store: SessionStore,
    meta: dict[str, Any],
    conversation: Callable[[str], Any] | None = None,
    limit: int = 200,
    heard: dict[str, list] | None = None,
) -> str:
    """:func:`first_said` of an open session (blocking).

    Without ``heard`` it goes on from what was heard of this store before.
    """
    if heard is None:
        heard = _heard_of.setdefault(store, {})

    def events(agent: str, start: int) -> Iterable[tuple[int, Any]]:
        store.events.flush_cache()
        return store.iter_events(agent, start)

    read = conversation or (lambda agent: said_with(store, agent))
    return first_said(meta, read, events, limit, heard)


def _messages(conversation: Callable[[str], Any], agent: str) -> list | None:
    try:
        return messages_of(conversation(agent))
    except Exception as exc:  # noqa: BLE001 - the events tell it as well
        logger.warning("Conversation unavailable", error=str(exc))
        return None


def _is_compacted(messages: list) -> bool:
    return any(isinstance(one, dict) and is_summary(one) for one in messages)


__all__ = ["first_said", "first_said_in", "heard_before", "is_same_session"]
