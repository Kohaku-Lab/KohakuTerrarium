"""What was said first in a session: what lists call one that has no name."""

from collections.abc import Callable, Iterable
from functools import partial
from typing import Any

from kohakuterrarium.core.conversation.snapshot import is_summary
from kohakuterrarium.session.history.speaker import Said
from kohakuterrarium.session.readonly.conversation import said_with
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.vault.io import read_prefix
from kohakuterrarium.studio.persistence.session_index.exchange import (
    first_words,
    is_prompt,
    messages_of,
    primary_agent,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def first_said(
    meta: dict[str, Any],
    conversation: Callable[[str], Any],
    events: Callable[[str], Iterable[Any]],
    limit: int = 200,
) -> str:
    """The first words of the user to the primary creature of a session, else to another
    one, else the first order somebody else gave.

    ``conversation`` returns the messages of a creature and ``events`` what was recorded
    of it, in order; that is read only for a beginning that a compaction took out.
    """
    primary, order = primary_agent(meta), ""
    others = [name for name in meta.get("agents") or [] if name != primary]
    for agent in [primary, *others] if primary else []:
        try:
            messages = _messages(conversation, agent)
            said = _first_of(messages, partial(events, agent))
            if said.text and said.by_user:
                return said.text[:limit]
            cleared = messages is not None and not any(map(is_prompt, messages))
            if agent == primary and cleared and _recorded(events(agent)).text:
                return ""
        except Exception as exc:  # noqa: BLE001 - it is listed without a name too
            logger.warning("What was said first is unreadable", error=str(exc))
            continue
        order = order or said.text[:limit]
    return order


def _first_of(messages: list | None, events: Callable[[], Iterable[Any]]) -> Said:
    """The first words to one creature, see :func:`first_words`."""
    kept = messages is not None and not _is_compacted(messages)
    before = Said("") if kept else _recorded(events())
    if before.text and before.by_user:
        return before
    later = first_words(messages)
    return later if (later.text and later.by_user) or not before.text else before


def _recorded(events: Iterable[Any]) -> Said:
    """:func:`first_words` of what was recorded."""
    typed = (e for e in events if isinstance(e, dict) and e.get("type") == "user_input")
    return first_words({**event, "role": "user"} for event in typed)


def first_said_in(
    store: SessionStore,
    meta: dict[str, Any],
    conversation: Callable[[str], Any] | None = None,
    limit: int = 200,
) -> str:
    """:func:`first_said` of an open session (blocking)."""

    def events(agent: str) -> Iterable[Any]:
        store.events.flush_cache()
        rows = read_prefix(store.events, f"{agent}:e", what="first input")
        return (event for _, event in rows)

    read = conversation or (lambda agent: said_with(store, agent))
    return first_said(meta, read, events, limit)


def _messages(conversation: Callable[[str], Any], agent: str) -> list | None:
    try:
        return messages_of(conversation(agent))
    except Exception as exc:  # noqa: BLE001 - the events tell it as well
        logger.warning("Conversation unavailable", error=str(exc))
        return None


def _is_compacted(messages: list) -> bool:
    return any(isinstance(one, dict) and is_summary(one) for one in messages)


__all__ = ["first_said", "first_said_in"]
