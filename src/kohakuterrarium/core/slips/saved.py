"""The slips that wait in a session while its agent does not run."""

from typing import Any

from kohakuterrarium.core.slips.model import Slip


def slips_key(agent: str) -> str:
    """Where a session keeps the waiting slips of ``agent``."""
    return f"{agent}:waiting_slips"


def slip_row(slip: Slip) -> dict[str, Any]:
    """What a session keeps of a waiting slip."""
    return {**slip.payload(), "pair": list(slip.pair) if slip.pair else None}


def saved_rows(store: Any, agent: str) -> list[dict[str, Any]]:
    """The waiting slips of ``agent`` in ``store``."""
    try:
        rows = store.state.get(slips_key(agent)) or []
    except KeyError:
        rows = []
    return [row for row in rows if isinstance(row, dict)]


def leave_slip(store: Any, agent: str, slip: Slip, *, instead_of: set[str]) -> None:
    """Let ``slip`` wait for an agent that is not running.

    It takes the place of every waiting slip about the same thing whose source is in
    ``instead_of``.
    """
    rows = [
        row
        for row in saved_rows(store, agent)
        if row.get("key") != slip.key or row.get("source") not in instead_of
    ]
    store.state[slips_key(agent)] = [*rows, slip_row(slip)]


__all__ = ["leave_slip", "saved_rows", "slip_row", "slips_key"]
