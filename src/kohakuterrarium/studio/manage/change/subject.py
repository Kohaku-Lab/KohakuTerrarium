"""What an action changes, as plain data that the host can be handed."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Subject:
    """A session, and the creature in it that is meant."""

    session_id: str
    # What the session is called in the answer.
    session: str
    # The part of the session that the creature is in.
    graph_id: str
    creature_id: str
    creature: str


# Carries out one action and says what became of it. ``args`` are the prepared ones.
Action = Callable[[Any, Subject, dict[str, Any]], Awaitable[str]]

__all__ = ["Action", "Subject"]
