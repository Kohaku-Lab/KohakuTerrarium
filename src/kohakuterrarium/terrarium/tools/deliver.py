"""Deliver a message straight into another creature's event queue."""

import asyncio
from typing import Any

from kohakuterrarium.core.events import create_creature_output_event
from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.terrarium.wiring.output import notify_inbound_delivery
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def deliver_direct(
    source: Any,
    target: Any,
    message: Any,
    event_type: str,
    *,
    reply: ReplyCapture | None = None,
) -> asyncio.Task:
    """Hand ``message`` to ``target`` as ``[direct from <source>]``.

    Returns the task running the target's turn; its failure is logged. The
    receiver's chat shows the inbound message ahead of that turn's output.
    ``reply`` collects the text ``target`` answers with, and the target is told so.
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
    notify_inbound_delivery(
        target.agent,
        source=source.name,
        to=target.name,
        content=message,
        with_content=True,
        source_event_type=event_type,
        turn_index=0,
    )
    task = asyncio.create_task(
        target.agent._process_event(event, **({"capture": reply} if reply else {})),
        name=f"{event_type}_{source.name}_to_{target.name}",
    )
    names = (source.name, target.name)
    task.add_done_callback(lambda done: _log_failure(done, event_type, *names))
    return task


def _log_failure(task: asyncio.Task, event_type: str, source: str, target: str) -> None:
    if task.cancelled() or task.exception() is None:
        return
    logger.warning(
        "Direct delivery failed inside the receiver",
        event_type=event_type,
        source=source,
        target=target,
        error=str(task.exception()),
    )
