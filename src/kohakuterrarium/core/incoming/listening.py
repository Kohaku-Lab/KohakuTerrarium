"""That the user hears the answer read aloud, as a creature is told of it.

A client says ``listening`` with a message that was spoken and whose answer it will read
aloud. The creature reads it beside each such message, since the next one may be typed.
"""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.core.conversation.slips import placed_slips
from kohakuterrarium.core.events import TriggerEvent

# The key of an event's context, and the source of its slips.
LISTENING = "listening"
TEXT = (
    "[The user spoke this message and hears your answer read aloud. Begin with the "
    "answer itself in a few short sentences, in the language they spoke; code, tables, "
    "paths and details may follow, they are only shown. A word that looks out of place "
    "may have been misheard.]"
)


def note_listening(agent: Any, events: Iterable[TriggerEvent]) -> None:
    """Let ``agent`` read it when one of ``events`` says so."""
    if any((event.context or {}).get(LISTENING) for event in events):
        _tell(agent)


def carry_listening(agent: Any, messages: Iterable[Any]) -> None:
    """Tell ``agent`` again what it was told with ``messages``, which are replaced."""
    if any(
        slip.source == LISTENING
        for message in messages
        for slip in placed_slips(message.metadata)
    ):
        _tell(agent)


def _tell(agent: Any) -> None:
    agent.add_slip(TEXT, source=LISTENING, key=LISTENING)


__all__ = ["LISTENING", "TEXT", "carry_listening", "note_listening"]
