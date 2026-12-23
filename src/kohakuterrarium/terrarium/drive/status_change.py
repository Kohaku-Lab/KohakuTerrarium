"""Who moved a Drive to the status it has, and when, in words.

Every surface shows the plain dict of :func:`change_to_dict`; the ones without
translations take their sentence from :func:`change_text`.
"""

from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from kohakuterrarium.terrarium.drive.models import (
    USER_INTERRUPTED_REASON,
    ActorRef,
    DriveRecord,
    DriveStatus,
)

_WORDS = {
    "started": "Started",
    "resumed": "Resumed",
    "restarted": "Started again",
    "waiting": "Set to wait",
    "blocked": "Blocked",
    "paused": "Paused",
    "completed": "Completed",
    "failed": "Marked as failed",
    "cancelled": "Cancelled",
    "retired": "Retired",
}


def _what(record: DriveRecord) -> str:
    before = record.status_change.before if record.status_change else None
    match record.status:
        case DriveStatus.ACTIVE if before is DriveStatus.CANCELLED:
            return "restarted"
        case DriveStatus.ACTIVE if before in (None, DriveStatus.DRAFT):
            return "started"
        case DriveStatus.ACTIVE:
            return "resumed"
        case DriveStatus.PAUSED if record.status_reason == USER_INTERRUPTED_REASON:
            return "interrupted"
    return record.status.value


def change_to_dict(record: DriveRecord) -> dict[str, Any] | None:
    """The last status change as ``what``, ``by`` and ``at``; None when unknown."""
    change = record.status_change
    if change is None:
        return None
    return {
        "what": _what(record),
        "by": change.by.format(),
        "at": change.at.isoformat(),
    }


def change_text(
    change: Mapping[str, Any] | None, names: Mapping[str, str] | None = None
) -> str:
    """What happened and who did it, for example ``Paused by the user``."""
    if not change:
        return ""
    if change["what"] == "interrupted":
        return "Paused: the user interrupted its turn"
    word = _WORDS.get(change["what"])
    if word is None:
        return ""
    return f"{word} by {actor_text(change['by'], names)}"


def change_time(change: Mapping[str, Any]) -> str:
    """The time of the change to the minute, in UTC."""
    at = datetime.fromisoformat(change["at"]).astimezone(timezone.utc)
    return f"{at:%Y-%m-%d %H:%M} UTC"


def actor_text(actor: str, names: Mapping[str, str] | None = None) -> str:
    """An actor for a reader; ``names`` has the names of creatures by id."""
    ref = ActorRef.parse(actor)
    match ref.kind:
        case "user":
            return "the user"
        case "system":
            return "KT"
        case "creature":
            return (names or {}).get(ref.identity, ref.identity)
    return actor


__all__ = ["actor_text", "change_text", "change_time", "change_to_dict"]
