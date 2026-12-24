"""A user's change of a pearl: on the disk before they hear of it, and told in the end."""

from typing import Any

from kohakuterrarium.core.slips.saved import saved_rows
from kohakuterrarium.session.pearls.book import KeptVersion, saved_version
from kohakuterrarium.session.pearls.told import SOURCE
from kohakuterrarium.utils.file.computer import computer_refusal


def write_out(store: Any) -> None:
    """Have everything recorded so far in the session's file (requires blocking).

    When the computer refuses that, it is a ``ComputerRefusedError``.
    """
    try:
        store.flush()
    except Exception as error:
        raise computer_refusal(error, store.path) or error


def _key(agent: str) -> str:
    return f"{agent}:begun_pearls"


def _begun(store: Any, agent: str) -> dict[str, Any]:
    try:
        rows = store.state.get(_key(agent))
    except KeyError:
        rows = None
    return dict(rows) if isinstance(rows, dict) else {}


def begin_change(
    store: Any, agent: str, before: KeptVersion | None, record: dict[str, Any]
) -> None:
    """Note that the user makes ``record`` from ``before`` (requires blocking)."""
    if before is not None:
        row = {"from": before.number, "version_id": record["version_id"]}
        rows = {**_begun(store, agent), record["pearl_id"]: row}
        store.state[_key(agent)] = rows


def end_change(store: Any, agent: str, pearl_id: str) -> None:
    """The creature's note about that change is kept (requires blocking)."""
    rows = _begun(store, agent)
    if rows.pop(pearl_id, None) is not None:
        store.state[_key(agent)] = rows


def untold_changes(store: Any, agent: str) -> list[tuple[KeptVersion, KeptVersion]]:
    """The changes that KT ended in the middle of, as what was and what is now.

    They are in the session, and no note about them waits (requires blocking).
    """
    found = []
    waiting = {
        row.get("key"): (row.get("meta") or {}).get("to")
        for row in saved_rows(store, agent)
        if row.get("source") == SOURCE
    }
    for pearl_id, row in _begun(store, agent).items():
        now = saved_version(store, agent, pearl_id)
        before = saved_version(store, agent, pearl_id, row["from"])
        if now is None or before is None or row["version_id"] not in now.ids:
            continue
        if waiting.get(pearl_id) != now.number:
            found.append((before, now))
    return found


__all__ = ["begin_change", "end_change", "untold_changes", "write_out"]
