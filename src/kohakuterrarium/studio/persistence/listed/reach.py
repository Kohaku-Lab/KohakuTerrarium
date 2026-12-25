"""Whether the machines of a saved session can be reached, and the sentence when not."""

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from typing import Any


def left_at(since: float) -> str:
    """When a machine left, short; "" when that is not known."""
    if not since:
        return ""
    left = datetime.fromtimestamp(since)
    today = left.date() == datetime.now().date()
    return f"{left:%H:%M}" if today else f"{left:%m-%d %H:%M}"


def out_of_reach(
    machines: Sequence[str], status: Mapping[str, Any]
) -> tuple[str, float] | None:
    """The ``machines`` that have a session and when they left (0: unknown), when none of
    them is connected.

    ``status`` is what a KT says of its machines (``/api/lab/status``).
    """
    there = {one["node_id"] for one in status.get("clients") or ()}
    if there.intersection(machines):
        return None
    left = {
        one["node_id"]: float(one.get("last_seen") or 0)
        for one in status.get("away") or ()
    }
    return ", ".join(machines), max(left.get(one, 0.0) for one in machines)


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
