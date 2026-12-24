"""One event stored twice in a row, as an output attached twice leaves it."""

import json
from collections.abc import Hashable, Iterable
from typing import Any

# Fields that identify a stored row rather than what it records.
_ROW_FIELDS = frozenset({"event_id", "ts"})
_SCALARS = frozenset({str, int, float, bool, type(None)})
_ABSENT = object()


def _event_signature_value(value: Any) -> Hashable:
    try:
        hash(value)
    except TypeError:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return value


def records_equal(one: dict[str, Any], other: dict[str, Any]) -> bool:
    """Whether two events record the same thing in two stored rows.

    Scalars compare directly. Containers compare as canonical JSON, and only
    once every scalar agrees; one object shared by both events is equal.
    """
    containers = []
    fields = 0
    for key, value in other.items():
        if key in _ROW_FIELDS:
            continue
        fields += 1
        previous = one.get(key, _ABSENT)
        if previous is value:
            continue
        if previous is _ABSENT:
            return False
        if type(previous) in _SCALARS and type(value) in _SCALARS:
            if previous != value:
                return False
        else:
            containers.append((previous, value))
    if fields != sum(key not in _ROW_FIELDS for key in one):
        return False
    return all(
        _event_signature_value(previous) == _event_signature_value(value)
        for previous, value in containers
    )


def dedupe_adjacent_duplicate_events(
    events: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Collapse identical adjacent persisted events.

    Duplicate sink attachment can persist equivalent neighboring rows with distinct
    identifiers and timestamps. Replay consumers collapse them while the raw log
    remains unchanged.
    """
    out: list[dict[str, Any]] = []
    for evt in events:
        if out and records_equal(out[-1], evt):
            continue
        out.append(evt)
    return out
