"""Joined record names of an open ``SessionStore``."""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.session.store.joined.names import (
    JOINED_KEY,
    JoinedNames,
    has_messages,
    resolve_joined,
)
from kohakuterrarium.session.store.joined.state import carry_state
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class JoinedNamesMixin:
    """Read a creature recorded under several names as one history."""

    # Owned by the handle part.
    _path: str
    _readonly: bool
    meta: Any
    state: Any
    events: Any
    subagents: Any
    conversation: Any
    turn_rollup: Any
    # Owned by the events part.
    _event_seq: dict[str, int]
    # Owned by the conversation part.
    load_conversation: Callable[[str], list[dict] | None]

    def _init_joined(self) -> None:
        self.joined = JoinedNames({})

    def _join_names(self) -> bool:
        """Install the views of joined names; return whether there are any.

        A writable store records the chains it finds, so later opens read keys
        only, and carries the newest per-creature state to each head.
        """
        joined = resolve_joined(
            self.meta.get,
            self.events,
            self._event_seq,
            lambda name: has_messages(self.load_conversation(name)),
        )
        if not joined:
            return False
        if not self._readonly and self.meta.get(JOINED_KEY) is None:
            self.record_joined(joined)
            logger.info(
                "Joined a renamed creature's history",
                path=self._path,
                names=joined.later_names(),
            )
        self.joined = joined
        self.events = joined.events(self.events)
        self.turn_rollup = joined.turn_rollups(self.turn_rollup)
        self.subagents = joined.subagents(self.subagents)
        self._event_seq.clear()
        return True

    def record_joined(self, joined: JoinedNames) -> None:
        """Save ``joined`` and bring the newest per-creature state to each head."""
        carry_state(self.state, self.conversation, self.lines, joined)
        self.meta[JOINED_KEY] = {
            head: chain.to_record() for head, chain in joined.chains.items()
        }
