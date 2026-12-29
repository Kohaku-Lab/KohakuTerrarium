"""Deliver a message straight into another creature's event queue."""

from typing import Any

from kohakuterrarium.core.events import create_creature_output_event
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.core.incoming.ways import ALONG
from kohakuterrarium.core.known_files.handover import (
    message_note,
    place_note,
    with_note,
)
from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.terrarium.spawn.answer import note_task
from kohakuterrarium.terrarium.wiring.output import inbound_notice


def explained(source: Any, message: Any, *, to: Any = None, machine: str = "") -> Any:
    """``message`` with a line on where the files are that it names, when one helps.

    ``to`` is the receiver; one that runs elsewhere is None, and ``machine`` names the
    machine of ``source``.
    """
    executor = getattr(getattr(to, "agent", None), "executor", None)
    folder = getattr(executor, "_working_dir", None)
    of_source, of_reader = _place_of(source), _place_of(to)
    if to is not None and of_source != of_reader:
        where = of_source or "the one KT runs on"
        return with_note(message, place_note(source.name, message, where))
    if to is None and of_source:
        return with_note(message, place_note(source.name, message, of_source))
    return with_note(message, message_note(source, message, folder, machine))


def _place_of(creature: Any) -> str:
    """The name of the place a creature works at; empty for the computer it lives on."""
    hands = hands_of(getattr(creature, "agent", None))
    return hands.place.label if hands is not None else ""


def deliver_direct(
    source: Any,
    target: Any,
    message: Any,
    event_type: str,
    *,
    reply: ReplyCapture | None = None,
    other_machine: bool = False,
    ways: list[dict[str, Any]] | None = None,
    hint: str = "",
) -> None:
    """Put ``message`` on ``target``'s queue as ``[direct from <source>]``.

    The receiver's chat shows it where a turn of the receiver takes it.
    ``reply`` collects the text ``target`` answers with, and the target is told so.
    ``other_machine`` marks a source that does not run here; ``ways`` are those of the
    message (:mod:`kohakuterrarium.core.incoming.ways`). ``hint`` stands after the
    message for ``target`` alone; one with ways of its own is told how to answer a creature.
    """
    sender = f"{source.name}, an agent outside KT" if is_guest(source) else source.name
    prompt = f"[direct from {sender}] {message}"
    if reply is not None:
        prompt += f"\n[Your written answer is sent back to {source.name}.]"
    own = getattr(target, "own_ways", None)
    if not hint and own is not None and reply is None and hasattr(source, "agent"):
        hint = own.answers(source.name)
    if hint:
        prompt += f"\n[{hint}]"
    event = create_creature_output_event(
        source=source.name,
        target=target.name,
        content=message,
        with_content=True,
        source_event_type=event_type,
        turn_index=0,
        prompt_override=prompt,
    )
    if ways:
        event.context[ALONG] = ways
    event.notice = inbound_notice(
        source=source.name,
        to=target.name,
        content=message,
        with_content=True,
        source_event_type=event_type,
        turn_index=0,
        cross_node=other_machine,
    )
    if reply is None:
        note_task(source, target, event_type)
    target.agent.post_event(event, **({"capture": reply} if reply else {}))
