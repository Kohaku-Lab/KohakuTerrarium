"""Sharing of equal branch paths across the events of one read."""

from collections.abc import Iterator
from itertools import chain

_FLAT = frozenset({int, float, str, bool, type(None)})


def share_branch_paths(events: Iterator[dict]) -> Iterator[dict]:
    """Yield events whose equal ``parent_branch_path`` lists are one shared list.

    A path that extends the one before it shares the pairs they have in common.
    """
    # Distinct paths by their length and last pair.
    shared: dict[tuple, list[list]] = {}
    # The list the previous event came with, and the shared list it stands for.
    given: list | None = None
    last: list | None = None
    for event in events:
        path = event.get("parent_branch_path") if isinstance(event, dict) else None
        if isinstance(path, list) and path:
            if path is not given:
                given = path
                if path != last:
                    if last is not None and path[: len(last)] == last:
                        path = last + path[len(last) :]
                    try:
                        key = (len(path), freeze_path(path[-1:]))
                        alike = shared.setdefault(key, [])
                    except TypeError:
                        last = None
                    else:
                        last = next((known for known in alike if known == path), None)
                        if last is None:
                            alike.append(path)
                            last = path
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
