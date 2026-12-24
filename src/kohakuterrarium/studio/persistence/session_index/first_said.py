"""What was said first in a session: what lists call one that has no name."""

from collections.abc import Callable, Iterable
from typing import Any

from kohakuterrarium.core.conversation.snapshot import is_summary
from kohakuterrarium.session.readonly.conversation import said_with
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.vault.io import read_prefix
from kohakuterrarium.studio.persistence.session_index.exchange import (
    first_prompt,
    messages_of,
    naming_text,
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
    """The first words of the user to the primary creature of a session.

    ``conversation`` returns the messages of a creature and ``events`` what was recorded
    of it, in order; that is read only for a beginning that a compaction took out.
    """
    agent = primary_agent(meta)
    if not agent:
        return ""
    try:
        messages = _messages(conversation, agent)
        if messages is None or _is_compacted(messages):
            for event in events(agent):
                if isinstance(event, dict) and event.get("type") == "user_input":
                    if text := naming_text(event.get("content"), limit):
                        return text
        return first_prompt(messages, limit)
    except Exception as exc:  # noqa: BLE001 - a session without a name is listed too
        logger.warning("What was said first is unreadable", error=str(exc))
        return ""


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
