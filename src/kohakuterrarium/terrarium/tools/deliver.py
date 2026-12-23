"""Deliver a message straight into another creature's event queue."""

from typing import Any

from kohakuterrarium.core.events import create_creature_output_event
from kohakuterrarium.terrarium.wiring.output import inbound_notice


def deliver_direct(source: Any, target: Any, message: Any, event_type: str) -> None:
    """Put ``message`` on ``target``'s queue as ``[direct from <source>]``.

    The receiver's chat shows it where a turn of the receiver takes it.
    """
    event = create_creature_output_event(
        source=source.name,
        target=target.name,
        content=message,
        with_content=True,
        source_event_type=event_type,
        turn_index=0,
        prompt_override=f"[direct from {source.name}] {message}",
    )
    event.notice = inbound_notice(
        source=source.name,
        to=target.name,
        content=message,
        with_content=True,
        source_event_type=event_type,
        turn_index=0,
    )
    target.agent.post_event(event)
