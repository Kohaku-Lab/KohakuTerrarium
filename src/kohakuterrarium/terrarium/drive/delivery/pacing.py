"""The pause of a drive whose turns get nothing done.

A drive that goes on by itself gets its next turn as soon as the last one ends. After
turns in a row that ran no tool and said little it waits, longer with every further one,
until its creature did something else or a user changed the drive.
"""

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from kohakuterrarium.terrarium.drive.models import DriveDelivery
from kohakuterrarium.terrarium.drive.standing import last_line

# The tools that only handle drives; they are no work on one.
DRIVE_TOOLS = ("drive_", "group_drive")
# A turn that said more than this got something done without a tool.
SHORT_ANSWER = 1000
FIRST_PAUSE_S = 60.0
LONGEST_PAUSE_S = 3600.0
_CALLS = frozenset({"tool_start", "subagent_start"})


def work_of(result: Any) -> dict[str, Any]:
    """The calls and seconds of a finished turn, what it said last, and whether it was
    ``idle``."""
    names = [
        str((call.metadata or {}).get("tool_name") or "")
        for call in getattr(result, "activities", None) or ()
        if call.kind in _CALLS
    ]
    said = (getattr(result, "text", "") or "").strip()
    worked = any(not name.startswith(DRIVE_TOOLS) for name in names)
    return {
        "tool_calls": len(names),
        "took_s": float(getattr(result, "duration_s", 0) or 0),
        "idle": not worked and len(said) < SHORT_ANSWER,
        "said": last_line(said),
    }


def idle_pause(deliveries: Iterable[DriveDelivery], since: datetime) -> float:
    """Seconds to wait after the last of ``deliveries``; turns before ``since`` are over."""
    ended = [
        each
        for each in deliveries
        if each.state == "acknowledged" and each.acknowledged_at is not None
    ]
    ended.sort(key=lambda each: each.acknowledged_at, reverse=True)
    idle = 0
    for each in ended:
        if not each.idle or each.acknowledged_at < since:
            break
        idle += 1
        if each.reason != "ready":
            # Something else than the turn before gave it this one.
            break
    if idle < 2:
        return 0.0
    return min(LONGEST_PAUSE_S, FIRST_PAUSE_S * 2 ** min(idle - 2, 10))


__all__ = ["idle_pause", "work_of"]
