"""What others did to the pearls of a creature that it never read of.

A session may move to another machine, or end, between the record of a change and the
slip about it. All of this requires blocking.
"""

from collections.abc import Iterable
from dataclasses import replace
from typing import Any

from kohakuterrarium.core.slips.model import SLIP_EVENT, Slip
from kohakuterrarium.core.slips.saved import leave_slip, saved_rows
from kohakuterrarium.session.pearls.book import saved_version
from kohakuterrarium.session.pearls.read import (
    deletions,
    ever_by_others,
    version_records,
)
from kohakuterrarium.session.pearls.told import (
    NOTED_BY,
    SOURCE,
    USER,
    change_slip,
    deletion_slip,
    is_same,
    tells_deletion,
)


def untold(store: Any, agent: str) -> list[Slip]:
    """What ``agent`` is to read, neither read nor waiting: deletions, then changes."""
    if not ever_by_others(store):
        return []
    gone = [deletion_slip(record) for record in _untold_deletions(store, agent)]
    return gone + _untold_changes(store, agent)


def leave_untold(store: Any, agents: Iterable[str]) -> None:
    """Have creatures that do not run read of :func:`untold`."""
    for agent in agents:
        for slip in untold(store, agent):
            leave_slip(store, agent, slip, instead_of=NOTED_BY)


def _untold_deletions(store: Any, agent: str) -> list[dict[str, Any]]:
    left = {record["pearl_id"]: record for record in deletions(store, agent)}
    for row in saved_rows(store, agent):
        if tells_deletion(row):
            left.pop(row.get("key"), None)
    oldest = next(iter(left.values()), None)
    if oldest is None:
        return []
    for event in store.iter_events_reversed(agent):
        if event.get("type") == SLIP_EVENT and tells_deletion(event):
            left.pop(event.get("key"), None)
        if not left or event.get("version_id") == oldest["version_id"]:
            break
    return list(left.values())


def _untold_changes(store: Any, agent: str) -> list[Slip]:
    """One slip for each pearl, from the version ``agent`` knows to the newest one."""
    left = _by_others_since(store, agent)
    # Newest first: a slip tells of versions that were recorded before it.
    after: set[str] = set()
    ends = {since[0]["version_id"] for since in left.values()}
    read: set[str] = set()
    for event in store.iter_events_reversed(agent) if ends else ():
        pearl_id = event.get("key")
        if event.get("type") == SLIP_EVENT and event.get("source") == SOURCE:
            if pearl_id in left and pearl_id not in read:
                read.add(pearl_id)
                to = (event.get("meta") or {}).get("to") or 0
                since = left[pearl_id]
                told = [
                    at
                    for at, one in enumerate(since)
                    if one["number"] <= to and one["version_id"] not in after
                ]
                left[pearl_id] = since[told[-1] if told else 0 :]
        elif version_id := event.get("version_id"):
            after.add(version_id)
            ends.discard(version_id)
            if not ends:
                break
    slips = [
        _slip(store, agent, pearl_id, since)
        for pearl_id, since in left.items()
        if len(since) > 1
    ]
    return [slip for slip in slips if slip is not None]


def _by_others_since(store: Any, agent: str) -> dict[str, list[dict[str, Any]]]:
    """The records of each pearl since ``agent``'s own last one, that one included.

    Only of pearls others changed since; a waiting slip that tells of the newest
    version counts as read, and an older one goes on from where it begins.
    """
    waiting = {
        row.get("key"): row.get("meta") or {}
        for row in saved_rows(store, agent)
        if row.get("source") == SOURCE
    }
    found = {}
    for pearl_id, records in version_records(store, agent).items():
        note = waiting.get(pearl_id, {})
        if not records or note.get("to") == records[-1]["number"]:
            continue
        own = [at for at, one in enumerate(records) if not _by_others(one, agent)]
        since = records[own[-1] if own else 0 :]
        if start := note.get("from"):
            since = [one for one in records if one["number"] >= start]
        if len(since) > 1:
            found[pearl_id] = since
    return found


def _slip(
    store: Any, agent: str, pearl_id: str, since: list[dict[str, Any]]
) -> Slip | None:
    """What was made of the first of ``since``; ``None`` when the last one is the same."""
    known, now = since[0], saved_version(store, agent, pearl_id)
    before = saved_version(store, agent, pearl_id, known["number"])
    if before is None or now is None:
        return None
    before = replace(before, title=known["title"])
    if is_same(before, now):
        return None
    makers = [
        USER if one.get("made_by") == "user" else one["by"]
        for one in since[1:]
        if _by_others(one, agent)
    ]
    return change_slip(before, now, makers)


def _by_others(record: dict[str, Any], agent: str) -> bool:
    return record.get("made_by") == "user" or record.get("by") not in (None, "", agent)


__all__ = ["leave_untold", "untold"]
