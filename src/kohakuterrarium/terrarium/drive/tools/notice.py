"""Tell both sides that a creature made a Drive run again that the user had stopped."""

from collections.abc import Sequence
from typing import Any
from uuid import uuid4

from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.terrarium.drive.models import (
    USER_INTERRUPT_OPERATION,
    DriveAuditRecord,
    DriveRecord,
    DriveStatus,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# What the user had done, and what the creature did.
_WORDS = {
    DriveStatus.PAUSED: ("paused", "resumed it", "resumed"),
    DriveStatus.CANCELLED: ("stopped", "started it again", "started"),
}


def stopped_by_user(audit: Sequence[DriveAuditRecord]) -> DriveStatus | None:
    """PAUSED or CANCELLED while that act of the user still holds.

    It holds until the Drive is active again or the user moves it on.
    """
    for row in reversed(audit):
        by_user = row.actor.kind == "user" or row.operation == USER_INTERRUPT_OPERATION
        if row.after_status in _WORDS:
            return row.after_status if by_user else None
        if row.after_status is DriveStatus.ACTIVE:
            return None
        if row.after_status is not None and by_user:
            return None
    return None


async def show_notice(creature: Any, card: dict[str, Any]) -> None:
    """Show a card in a creature's chat; its session keeps it for a user who is away."""
    router = getattr(creature.agent, "output_router", None)
    if router is None:
        return
    event = OutputEvent(type="card", id=f"drive_{uuid4().hex[:12]}", payload=card)
    try:
        await router.emit(event)
    except Exception as exc:
        logger.warning("Drive notice not shown", error=str(exc), exc_info=True)


async def note_running_again(
    creature: Any, record: DriveRecord, stopped: DriveStatus | None
) -> str:
    """Show the user a card about it, in the chat of the creature that did it.

    Returns what that creature is told; empty when nothing of the user's was undone.
    """
    if stopped is None or record.status is not DriveStatus.ACTIVE:
        return ""
    had, did, word = _WORDS[stopped]
    card = {
        "title": f"{creature.name} {word} a Drive you had {had}",
        "body": record.title,
        "accent": "warning",
    }
    if hasattr(creature, "cards"):
        # A creature of another machine: that machine shows it.
        creature.cards.append(card)
    else:
        await show_notice(creature, card)
    return f"The user had {had} this drive. Tell them that you {did}, and why."


__all__ = ["note_running_again", "show_notice", "stopped_by_user"]
