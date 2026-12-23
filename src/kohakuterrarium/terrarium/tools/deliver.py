"""Deliver a message straight into another creature's event queue."""

from typing import Any

from kohakuterrarium.core.events import create_creature_output_event
from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.terrarium.wiring.output import inbound_notice

# The kind of the first task of a creature.
SPAWN_KIND = "group_add_node"


def deliver_direct(
    source: Any,
    target: Any,
    message: Any,
    event_type: str,
    *,
    reply: ReplyCapture | None = None,
    other_machine: bool = False,
) -> None:
    """Put ``message`` on ``target``'s queue as ``[direct from <source>]``.

    The receiver's chat shows it where a turn of the receiver takes it.
    ``reply`` collects the text ``target`` answers with, and the target is told so.
    ``other_machine`` marks a source that does not run here.
    """
    sender = f"{source.name}, an agent outside KT" if is_guest(source) else source.name
    prompt = f"[direct from {sender}] {message}"
    if reply is not None:
        prompt += f"\n[Your written answer is sent back to {source.name}.]"
    event = create_creature_output_event(
        source=source.name,
        target=target.name,
        content=message,
        with_content=True,
        source_event_type=event_type,
        turn_index=0,
        prompt_override=prompt,
    )
    event.notice = inbound_notice(
        source=source.name,
        to=target.name,
        content=message,
        with_content=True,
        source_event_type=event_type,
        turn_index=0,
        cross_node=other_machine,
    )
    target.agent.post_event(event, **({"capture": reply} if reply else {}))
