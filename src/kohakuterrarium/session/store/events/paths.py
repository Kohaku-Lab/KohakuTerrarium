"""Sharing of equal branch paths across the events of one read."""

from collections.abc import Iterator
from itertools import chain

_FLAT = frozenset({int, float, str, bool, type(None)})


def share_branch_paths(events: Iterator[dict]) -> Iterator[dict]:
    """Yield events whose equal ``parent_branch_path`` lists are one shared list."""
    shared: dict[tuple, list] = {}
    # The list the previous event came with, and the shared list it stands for.
    given: list | None = None
    last: list | None = None
    for event in events:
        path = event.get("parent_branch_path") if isinstance(event, dict) else None
        if isinstance(path, list) and path:
            if path is not given:
                given = path
                if path != last:
                    try:
                        last = shared.setdefault(freeze_path(path), path)
                    except TypeError:
                        last = None
            if last is not None:
                event["parent_branch_path"] = last
        yield event


def freeze_path(value: list) -> tuple:
    """Turn nested lists into tuples so equal values can be shared."""
    if set(map(type, value)) == {list} and _FLAT.issuperset(
        map(type, chain.from_iterable(value))
    ):
        return tuple(map(tuple, value))
    return tuple(
        freeze_path(item) if isinstance(item, list) else item for item in value
    )
