"""Who hears of sessions: a Gem, or an agent outside KT that manages it."""

from typing import Protocol


class ListenerState(Protocol):
    """What is kept of it; ``follows`` is changed by the watcher."""

    # The file of the session it lives in; empty when it lives in none.
    session_path: str
    # Lasting paths of the sessions it hears from: "always", or "once" until the next end.
    follows: dict[str, str]


class ListenerSettings(Protocol):
    """How long news is collected, how much is quoted, when questions close."""

    collect_seconds: float
    calm_wakes_per_hour: int
    longest_collect_seconds: float
    quote_chars: int
    unanswered_minutes: float


class Listener(Protocol):
    """The one a :class:`~.watcher.Watcher` listens for."""

    id: str
    name: str
    state: ListenerState
    settings: ListenerSettings


__all__ = ["Listener", "ListenerSettings", "ListenerState"]
