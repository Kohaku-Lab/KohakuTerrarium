"""Whether the machines of a saved session can be reached, and the sentence when not."""

from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any

from kohakuterrarium.studio.persistence.listed.rows import Row


def left_at(since: float) -> str:
    """When a machine left, short; "" when that is not known."""
    if not since:
        return ""
    left = datetime.fromtimestamp(since)
    today = left.date() == datetime.now().date()
    return f"{left:%H:%M}" if today else f"{left:%m-%d %H:%M}"


def out_of_reach(row: Row, status: Mapping[str, Any]) -> tuple[str, float] | None:
    """The machines of ``row`` and when they left (0: unknown), when nobody has a part now.

    ``status`` is what a KT says of its machines (``/api/lab/status``).
    """
    there = {one["node_id"] for one in status.get("clients") or ()}
    if row.here is not None or there.intersection(row.machines):
        return None
    left = {
        one["node_id"]: float(one.get("last_seen") or 0)
        for one in status.get("away") or ()
    }
    return ", ".join(row.machines), max(left.get(one, 0.0) for one in row.machines)


def away_words(say: Callable[..., str], session: str, away: tuple[str, float]) -> str:
    """The sentence about a session that waits for its machine; ``say`` knows the words of
    ``session.machines.words``."""
    machine, since = away
    if left := left_at(since):
        return say(
            '"{session}" is on {machine}, which is away since {left}; it can go on there once {machine} is back.',
            session=session,
            machine=machine,
            left=left,
        )
    return say(
        '"{session}" is on {machine}, which is not connected now; it can go on there once {machine} is back.',
        session=session,
        machine=machine,
    )


__all__ = ["away_words", "left_at", "out_of_reach"]
