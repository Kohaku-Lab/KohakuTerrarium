"""The slips that wait in a session while its agent does not run."""

from collections.abc import Collection
from typing import Any

from kohakuterrarium.core.slips.model import Slip
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How far the clock may have been set back between a slip and the event that tells it.
CLOCK_SET_BACK = 60.0


def slips_key(agent: str) -> str:
    """Where a session keeps the waiting slips of ``agent``."""
    return f"{agent}:waiting_slips"


def slip_row(slip: Slip) -> dict[str, Any]:
    """What a session keeps of a waiting slip."""
    pair = list(slip.pair) if slip.pair else None
    return {**slip.payload(), "pair": pair, "made": slip.made}


def saved_rows(store: Any, agent: str) -> list[dict[str, Any]]:
    """The waiting slips of ``agent`` in ``store``."""
    try:
        rows = store.state.get(slips_key(agent)) or []
    except KeyError:
        rows = []
    return [row for row in rows if isinstance(row, dict)]


def unread_rows(store: Any, agent: str) -> list[dict[str, Any]]:
    """The waiting slips of ``agent`` that its event log does not hold (requires blocking).

    The log is read back to when the oldest of them was written.
    """
    rows = saved_rows(store, agent)
    waiting = {row.get("slip_id") for row in rows}
    since = min((row.get("made") or 0 for row in rows), default=0) - CLOCK_SET_BACK
    for event in store.iter_events_reversed(agent) if rows else ():
        waiting.discard(event.get("slip_id"))
        if not waiting or (event.get("ts") or since) < since:
            break
    return [row for row in rows if row.get("slip_id") in waiting]


def save_rows(store: Any, agent: str, rows: list[dict[str, Any]]) -> None:
    """Keep ``rows`` as all that wait, once the events so far are on disk (requires blocking)."""
    try:
        store.flush_or_hold()
        store.state[slips_key(agent)] = rows
    except Exception as e:  # noqa: BLE001 - they still reach a running agent
        logger.warning("Waiting slips not saved", error=str(e))


def told_in_slips(store: Any, agent: str, what: str) -> set[str]:
    """The ids that the waiting slips of ``agent`` name as ``what`` in their ``meta``."""
    metas = [row.get("meta") or {} for row in saved_rows(store, agent)]
    return {one for meta in metas for one in meta.get(what) or ()}


def leave_slip(
    store: Any, agent: str, slip: Slip, *, instead_of: Collection[str]
) -> None:
    """Let ``slip`` wait for an agent that is not running.

    It takes the place of every waiting slip about the same thing whose source is in
    ``instead_of``.
    """
    rows = _others(store, agent, slip.key, instead_of)
    store.state[slips_key(agent)] = [*rows, slip_row(slip)]


def drop_slips(store: Any, agent: str, key: str, sources: Collection[str]) -> None:
    """Let nothing of ``sources`` about ``key`` wait for an agent that is not running."""
    store.state[slips_key(agent)] = _others(store, agent, key, sources)


def _others(
    store: Any, agent: str, key: str | None, sources: Collection[str]
) -> list[dict[str, Any]]:
    return [
        row
        for row in saved_rows(store, agent)
        if row.get("key") != key or row.get("source") not in sources
    ]


__all__ = [
    "drop_slips",
    "leave_slip",
    "save_rows",
    "saved_rows",
    "slip_row",
    "slips_key",
    "told_in_slips",
    "unread_rows",
]
