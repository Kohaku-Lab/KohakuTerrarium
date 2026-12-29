"""Those who write in a channel and belong to no graph: the managers of the whole KT.

Such a one has a ``sender_id`` of its own. What it says in a channel, and what the user
says to it there, is no reason for a member to begin a turn.
"""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from kohakuterrarium.core.channel import ChannelMessage

# In ``ChannelMessage.attention``: whom from outside the message is from or for, name by id.
OUTSIDE = "outside"
_PREFIX = "outside:"


def outside_id(kind: str, ident: str) -> str:
    """The ``sender_id`` of the manager ``ident`` of this ``kind``."""
    return f"{_PREFIX}{kind}:{ident}"


def is_outside(sender_id: Any) -> bool:
    return isinstance(sender_id, str) and sender_id.startswith(_PREFIX)


def outside_of(message: "ChannelMessage") -> dict[str, str]:
    """Whom from outside ``message`` is from, for, or an answer to."""
    marked = (message.attention or {}).get(OUTSIDE)
    found = dict(marked) if isinstance(marked, Mapping) else {}
    if is_outside(message.sender_id):
        found[message.sender_id] = message.sender
    quote = message.quote or {}
    if message.sender_id is None and is_outside(quote.get("sender_id")):
        found[quote["sender_id"]] = quote.get("sender") or ""
    return found


__all__ = ["OUTSIDE", "is_outside", "outside_id", "outside_of"]
