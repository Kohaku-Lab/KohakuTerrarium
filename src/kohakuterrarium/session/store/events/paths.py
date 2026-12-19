"""Sharing of equal branch paths across the events of one read."""

from collections.abc import Iterator


def share_branch_paths(events: Iterator[dict]) -> Iterator[dict]:
    """Yield events whose equal ``parent_branch_path`` lists are one shared list."""
    shared: dict[tuple, list] = {}
    last: list | None = None
    for event in events:
        path = event.get("parent_branch_path") if isinstance(event, dict) else None
        if isinstance(path, list) and path:
            if path is not last and path != last:
                try:
                    last = shared.setdefault(freeze_path(path), path)
                except TypeError:
                    last = None
            if last is not None:
                event["parent_branch_path"] = last
        yield event


def freeze_path(value: list) -> tuple:
    """Turn nested lists into tuples so equal values can be shared."""
    return tuple(
        freeze_path(item) if isinstance(item, list) else item for item in value
    )
