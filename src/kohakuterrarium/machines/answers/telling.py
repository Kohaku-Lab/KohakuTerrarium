"""Tell a creature that a message of it did not arrive."""

from typing import Any

from kohakuterrarium.core.events import create_error_event
from kohakuterrarium.laboratory.delivery.held import Delivery
from kohakuterrarium.session.unread_mail import until_kept

# How much of a message its sender is reminded of when it is given up.
_QUOTED_CHARS = 500


def words_of(content: Any) -> str:
    """The text of a message, without the pictures in it."""
    if not isinstance(content, list):
        return str(content)
    parts = [part for part in content if isinstance(part, dict)]
    return "\n".join(str(part["text"]) for part in parts if part.get("text"))


def absent_sender(engine: Any, graph_id: str) -> Delivery:
    """What becomes of a message whose sender is not here.

    It waits until the sender's session is resumed; that of a removed one is lost.
    """
    here = graph_id in engine._topology.graphs
    removed = here and not engine.arrivals.is_coming(graph_id)
    return Delivery.LOST if removed else Delivery.HELD


async def tell_sender(
    engine: Any, creature_id: str | None, graph_id: str, text: str, content: Any
) -> bool:
    """Tell it ``text`` and what ``content`` was; False until its session runs.

    A creature that was removed or stopped is told nothing.
    """
    if not creature_id:
        return True
    creature = engine._creatures.get(creature_id)
    if creature is not None and engine.arrivals.is_coming(creature.graph_id):
        return False
    if creature is None:
        return absent_sender(engine, graph_id) is Delivery.LOST
    if creature.is_running:
        quoted = words_of(content)[:_QUOTED_CHARS]
        event = create_error_event("message_not_delivered", f"{text} It was: {quoted}")
        creature.agent.post_event(event)
        await until_kept(creature.agent)
    return True


__all__ = ["absent_sender", "tell_sender", "words_of"]
