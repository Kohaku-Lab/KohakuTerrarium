"""Telling a creature that a channel message was written without knowing its last one."""

from typing import Any

from kohakuterrarium.core.agent.turn.own_chat import wrote_after
from kohakuterrarium.core.channel import UNREAD
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.llm.message import TextPart
from kohakuterrarium.modules.trigger.channel_text import not_read_yet


def tell_crossed(agent: Any, events: list[TriggerEvent]) -> None:
    """Add a line to each channel message in ``events`` whose sender had not read what
    the creature last wrote in that channel."""
    channels = getattr(getattr(agent, "environment", None), "shared_channels", None)
    own_id = getattr(agent, "_creature_id", None)
    for event in events:
        context = event.context or {}
        if event.type != EventType.CHANNEL_MESSAGE or not own_id:
            continue
        channel = channels.get(context.get("channel", "")) if channels else None
        crossed = own_id in (context.get(UNREAD) or ()) or wrote_after(
            channel, context.get("message_id", ""), own_id
        )
        line = not_read_yet(str(context.get("sender") or ""))
        if crossed and line not in (context.get("note") or ""):
            _add(event, line)


def _add(event: TriggerEvent, line: str) -> None:
    note = event.context.get("note")
    event.context["note"] = f"{note}\n{line}" if note else line
    if event.prompt_override:
        event.prompt_override = f"{event.prompt_override}\n{line}"
    if isinstance(event.content, str):
        event.content = f"{event.content}\n{line}"
    elif not event.prompt_override:
        event.content = [*(event.content or []), TextPart(text=line)]


__all__ = ["tell_crossed"]
