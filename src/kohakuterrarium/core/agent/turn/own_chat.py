"""Which channel messages a turn answered in the creature's own chat."""

from typing import Any

from kohakuterrarium.core.events import EventType


def answered_in_own_chat(agent: Any) -> list[str]:
    """Ids of the channel messages that got their answer outside their channel.

    Of the messages a turn took from one channel only the last counts, and none
    when the creature wrote into the channel after it. Call it while the turn
    that wrote the answer is still open.
    """
    channels = getattr(getattr(agent, "environment", None), "shared_channels", None)
    if channels is None:
        return []
    last: dict[str, str] = {}
    for envelope in agent.running_turn.run if agent.running_turn else ():
        context = envelope.event.context or {}
        if envelope.event.type != EventType.CHANNEL_MESSAGE or envelope.withdrawn:
            continue
        if context.get("message_id"):
            last[context.get("channel", "")] = context["message_id"]
    own_id = getattr(agent, "_creature_id", None)
    return [
        message_id
        for name, message_id in last.items()
        if not wrote_after(channels.get(name), message_id, own_id)
    ]


def wrote_after(channel: Any, message_id: str, creature_id: str | None) -> bool:
    """Whether a creature wrote into ``channel`` after the message."""
    for message in reversed(getattr(channel, "history", None) or []):
        if message.message_id == message_id:
            return False
        if creature_id and message.sender_id == creature_id:
            return True
    return False


__all__ = ["answered_in_own_chat", "wrote_after"]
